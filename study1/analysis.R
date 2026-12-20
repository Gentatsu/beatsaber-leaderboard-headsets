#!/usr/bin/env Rscript
# PREREG s5-7 models on prep.py output. `Rscript analysis.R OUT_DIR`. Prints counts/convergence only.
suppressMessages({
  library(data.table)
  library(lme4)
  library(fixest)
})
args <- commandArgs(TRUE)
out <- args[1]
meta <- jsonlite::fromJSON(file.path(out, "prep_meta.json"))
BLIND <- isTRUE(meta$blind)
QUICK <- Sys.getenv("QUICK", "0") == "1" # skip the slow GLMM robustness refits (sim checks only)
dir.create(file.path(out, "tables"), showWarnings = FALSE)
dir.create(file.path(out, "figs"), showWarnings = FALSE)
SESOI_ACC <- 0.25
SESOI_LOR <- log(c(0.87, 1.15))
REF_MAIN <- -6:-3
POST <- 2:5
WINDOWS <- list(main = list(ref = -6:-3, post = 2:5), w4 = list(ref = -6:-2, post = 1:5), w12 = list(ref = -6:-4, post = 3:5))
H1 <- "Q2>Q3"
H2 <- "Q3>Q2"
log_ <- function(...) cat(format(Sys.time(), "%H:%M:%S"), sprintf(...), "\n")
t0 <- Sys.time()
res <- list() # every estimate lands here: list(name=data.table)
conv <- list()
guard <- function(label, expr) tryCatch(expr, error = function(e) {
  log_("FAILED %s: %s", label, conditionMessage(e))
  conv[[label]] <<- data.table(model = label, converged = FALSE, messages = paste("ERROR:", conditionMessage(e)))
  NULL
})

# ---------- data ----------
d_all <- fread(file.path(out, "analysis.csv.gz"), colClasses = list(character = c("lb", "ev", "month", "cohort")))
pairs <- fread(file.path(out, "pairs.csv"))
grp <- setNames(pairs$model_group, pairs$pair)
ev <- fread(file.path(out, "events.csv"), colClasses = list(character = "ev"))
d_all[, g := grp[pair]]
d_all[ev, plat_ev := i.plat, on = "ev"]
d_all[, month := factor(month)]
d_all[, pid := factor(pid)]
d_all[, n := round(expm1(lpr))]
miss <- d_all[, sum(is.na(stars) | is.na(accr))]
if (miss) log_("dropping %d rows with a star rating but no accRating", miss)
d_all <- d_all[!is.na(stars) & !is.na(accr)]
GROUPS <- c(H1, H2, setdiff(sort(unique(d_all$g)), c(H1, H2, "other")))
log_("rows %d, players %d, events %d (primary %d); groups: %s", nrow(d_all), uniqueN(d_all$pid), uniqueN(d_all$ev),
     uniqueN(d_all[first == 1, ev]), paste(GROUPS, collapse = ", "))

# gk: one factor for pair x event-bin with every pair's reference bins as the base level "ref"
add_gk <- function(d, ref, gcol = "g") {
  lv <- d[, sprintf("%s|%+d", get(gcol), k)]
  lv[d$k %in% ref] <- "ref"
  d[, gk := relevel(factor(lv), "ref")]
  invisible(d)
}

# ---------- player-clustered sandwich for (G)LMM fixed effects ----------
# Working marginal model per player: V_p = diag(1/w) + Z_p G Z_p'. LMM: w = 1/sigma^2, e = y - Xb.
# GLMM (linearised at convergence): w = mu(1-mu), e = eta - Xb + (y - mu)/w. CR1 small-sample factor.
rs <- function(x, g, np) { # rowsum into all np clusters (rows for absent clusters stay 0)
  x <- as.matrix(x)
  r <- rowsum(x, g)
  m <- matrix(0, np, ncol(x))
  m[as.integer(rownames(r)), ] <- r
  if (ncol(m) == 1) drop(m) else m
}
cr_vcov <- function(X, e, w, Z, G, cl, model_based = FALSE) {
  cl <- as.integer(factor(cl))
  np <- max(cl)
  q <- ncol(Z)
  B <- matrix(0, ncol(X), ncol(X))
  XWe <- matrix(0, np, ncol(X))
  C <- replicate(q, matrix(0, np, ncol(X)), simplify = FALSE)
  for (rows in split(seq_len(nrow(X)), ceiling(seq_len(nrow(X)) / 2e5))) {
    WX <- X[rows, , drop = FALSE] * w[rows]
    B <- B + crossprod(X[rows, , drop = FALSE], WX)
    XWe <- XWe + rs(WX * e[rows], cl[rows], np)
    for (j in 1:q) C[[j]] <- C[[j]] + rs(WX * Z[rows, j], cl[rows], np)
  }
  ZWZ <- array(0, c(np, q, q))
  for (j in 1:q) for (l in 1:q) ZWZ[, j, l] <- rs(w * Z[, j] * Z[, l], cl, np)
  ZWe <- sapply(1:q, function(j) rs(w * Z[, j] * e, cl, np))
  S <- XWe
  for (p in 1:np) {
    Cp <- sapply(C, function(m) m[p, ])
    Mi <- G %*% solve(diag(q) + ZWZ[p, , ] %*% G) # = (G^-1 + ZWZ)^-1, valid for singular G
    B <- B - Cp %*% Mi %*% t(Cp)
    S[p, ] <- S[p, ] - Cp %*% Mi %*% ZWe[p, ]
  }
  Bi <- solve(B)
  V <- if (model_based) Bi else Bi %*% crossprod(S) %*% Bi * np / (np - 1)
  dimnames(V) <- list(colnames(X), colnames(X))
  V
}

robust_vcov <- function(fit, d) {
  X <- getME(fit, "X")
  b <- fixef(fit)
  G <- as.matrix(VarCorr(fit)$pid)
  Z <- cbind(1, d[[attr(fit, "slope")]])
  # crossed/nested terms other than the player block (map, event) enter as known BLUP offsets (approximation)
  rp <- as.matrix(ranef(fit)$pid)[as.character(d$pid), , drop = FALSE]
  other <- drop(getME(fit, "Z") %*% getME(fit, "b")) - rowSums(Z * rp)
  if (isGLMM(fit)) {
    mu <- fitted(fit)
    w <- pmax(mu * (1 - mu), 1e-8)
    e <- qlogis(mu) - drop(X %*% b) - other + (getME(fit, "y") - mu) / w
  } else {
    w <- rep(1 / sigma(fit)^2, nrow(X))
    e <- getME(fit, "y") - drop(X %*% b) - other
  }
  cr_vcov(X, e, w, Z, G, d$pid)
}

conv_info <- function(fit, name) {
  msg <- fit@optinfo$conv$lme4$messages
  conv[[name]] <<- data.table(model = name, n = nobs(fit), players = ngrps(fit)[["pid"]],
                              singular = isSingular(fit), converged = is.null(msg),
                              messages = paste(msg, collapse = "; "))
  log_("fit %s: n=%d players=%d converged=%s singular=%s %s", name, nobs(fit), ngrps(fit)[["pid"]],
       is.null(msg), isSingular(fit), paste(msg, collapse = "; "))
}

fit_mm <- function(d, ref, outcome, gcol = "g", slope = "lpr", map_re = FALSE, ev_re = FALSE, REML = TRUE, name = "") {
  add_gk(d, ref, gcol)
  d[, month := droplevels(month)]
  # centred copy of the practice term: same model, but decorrelates the random intercept and slope (speed)
  d[, slc := get(slope) - mean(get(slope))]
  slope <- "slc"
  cov <- if (map_re) "" else "stars + accr +"
  re <- sprintf("(1 + %s | pid)%s%s", slope, if (map_re) " + (1 | lb)" else "", if (ev_re) " + (1 | ev)" else "")
  ng <- uniqueN(d[[gcol]])
  f <- as.formula(sprintf("%s ~ %s %s + month %s + gk + %s", outcome, cov, slope, if (ng > 1) paste("+", gcol) else "", re))
  fit <- if (outcome == "acc") {
    lmer(f, d, REML = REML, control = lmerControl(calc.derivs = FALSE))
  } else {
    glmer(f, d, family = binomial, nAGQ = 0, control = glmerControl(calc.derivs = FALSE)) # nAGQ=1 took > 25 min per fit
  }
  attr(fit, "slope") <- slope
  conv_info(fit, name)
  fit
}


contrast <- function(b, V, L, df) {
  est <- sum(L * b[names(L)])
  se <- sqrt(drop(t(L) %*% V[names(L), names(L)] %*% L))
  data.table(est = est, se = se, df = df, p = 2 * pt(-abs(est / se), df))
}

theta_L <- function(b, g, post) {
  nm <- sprintf("gk%s|%+d", g, post)
  nm <- nm[nm %in% names(b)]
  if (!length(nm)) return(NULL)
  setNames(rep(1 / length(nm), length(nm)), nm)
}

tost <- function(est, se, df, lo, hi) {
  p <- max(pt((est - lo) / se, df, lower.tail = FALSE), pt((est - hi) / se, df))
  list(p_tost = p, ci90_lo = est - qt(0.95, df) * se, ci90_hi = est + qt(0.95, df) * se)
}

verdict <- function(p, p_tost) {
  if (p < 0.05 && p_tost < 0.05) "real but negligible"
  else if (p < 0.05) "effect outside SESOI band (significant)"
  else if (p_tost < 0.05) "equivalent to zero within SESOI"
  else "inconclusive"
}

# theta and delta_k per group from one fit + its robust V
summarise_fit <- function(fit, V, d, post, label, groups = GROUPS, gcol = "g") {
  b <- fixef(fit)
  df <- uniqueN(d$pid) - 1
  th <- rbindlist(lapply(groups, function(g) {
    L <- theta_L(b, g, post)
    if (is.null(L)) return(NULL)
    cbind(model = label, group = g, players = uniqueN(d$pid[d[[gcol]] == g]), contrast(b, V, L, df))
  }))
  dl <- rbindlist(lapply(groups, function(g) {
    nm <- grep(sprintf("^gk%s\\|", gsub("([][{}()+*^$|\\\\?.])", "\\\\\\1", g)), names(b), value = TRUE)
    if (!length(nm)) return(NULL)
    data.table(model = label, group = g, k = as.integer(sub(".*\\|", "", nm)), est = b[nm], se = sqrt(diag(V)[nm]))
  }))
  list(theta = th, delta = dl)
}

hyp_table <- function(sm, outcome) {
  th <- sm$theta
  lo <- if (outcome == "acc") -SESOI_ACC else SESOI_LOR[1]
  hi <- if (outcome == "acc") SESOI_ACC else SESOI_LOR[2]
  rows <- list()
  if (H1 %in% th$group) {
    r <- th[group == H1]
    tt <- tost(r$est, r$se, r$df, lo, hi)
    rows[[1]] <- data.table(hypothesis = if (outcome == "acc") "H1" else "H3", contrast = "theta Q2>Q3",
                            est = r$est, se = r$se, p = r$p, p_tost = tt$p_tost, ci90_lo = tt$ci90_lo, ci90_hi = tt$ci90_hi,
                            verdict = verdict(r$p, tt$p_tost))
  }
  rows
}

# Rambachan-Roth relative magnitudes, Mbar = 1, on the bin -3 reference fit (anticipation bins count as post)
honest <- function(b, V, g, df) {
  pre <- sprintf("gk%s|%+d", g, -6:-4)
  post <- sprintf("gk%s|%+d", g, -2:7)
  post <- post[post %in% names(b)]
  if (!all(pre %in% names(b))) return(NULL)
  ks <- as.integer(sub(".*\\|", "", post))
  l <- ifelse(ks %in% POST, 1 / sum(ks %in% POST), 0)
  bh <- b[c(pre, post)]
  S <- V[c(pre, post), c(pre, post)]
  S <- (S + t(S)) / 2
  est <- sum(l * b[post])
  se <- sqrt(drop(t(l) %*% V[post, post] %*% l))
  pre_path <- c(b[pre], 0) # -6, -5, -4, ref -3
  M0 <- max(abs(diff(pre_path)))
  j <- ks + 3
  bias <- 1 * M0 * sum(l * j)
  out <- data.table(group = g, theta_ref3 = est, se = se, M0 = M0, id_lo = est - bias, id_hi = est + bias,
                    ci_lo = est - bias - qnorm(0.975) * se, ci_hi = est + bias + qnorm(0.975) * se, method = "manual RM bounds")
  if (requireNamespace("HonestDiD", quietly = TRUE)) {
    h <- tryCatch(HonestDiD::createSensitivityResults_relativeMagnitudes(
      betahat = unname(bh), sigma = unname(S), numPrePeriods = length(pre), numPostPeriods = length(post),
      l_vec = l, Mbarvec = 1), error = function(e) NULL)
    if (!is.null(h)) out <- rbind(out, data.table(group = g, theta_ref3 = est, se = se, M0 = M0, id_lo = NA, id_hi = NA,
                                                  ci_lo = h$lb[1], ci_hi = h$ub[1], method = paste("HonestDiD", h$method[1])))
  }
  out
}

pretrend <- function(fit, V, d, label, outcome) {
  b <- fixef(fit)
  df <- uniqueN(d$pid) - 1
  sesoi <- if (outcome == "acc") SESOI_ACC else max(abs(SESOI_LOR))
  rbindlist(lapply(GROUPS, function(g) {
    nm <- sprintf("gk%s|%+d", g, -6:-4)
    if (!all(nm %in% names(b))) return(NULL)
    W <- drop(t(b[nm]) %*% solve(V[nm, nm]) %*% b[nm])
    p <- pchisq(W, 3, lower.tail = FALSE)
    big <- any(abs(b[nm]) > sesoi)
    data.table(model = label, group = g, wald = W, df = 3, p = p, max_abs_lead = max(abs(b[nm])),
               lead_exceeds_sesoi = big, point_identified = !(p < 0.05 || big))
  }))
}

ame <- function(fit, V, d, g, post, draws = 500) {
  b <- fixef(fit)
  eta <- predict(fit, type = "link")
  nm <- sprintf("gk%s|%+d", g, post)
  nm <- nm[nm %in% names(b)]
  if (!length(nm)) return(NULL)
  idx <- lapply(nm, function(x) which(as.character(d$gk) == sub("^gk", "", x)))
  base <- lapply(seq_along(nm), function(i) eta[idx[[i]]] - b[nm[i]])
  f <- function(delta) mean(sapply(seq_along(nm), function(i) mean(plogis(base[[i]] + delta[i]) - plogis(base[[i]]))))
  sims <- MASS::mvrnorm(draws, b[nm], V[nm, nm])
  s <- apply(sims, 1, f)
  data.table(group = g, ame_pp = 100 * f(b[nm]), lo = 100 * quantile(s, 0.025), hi = 100 * quantile(s, 0.975))
}

run_mm <- function(d, ref, post, outcome, label, ...) {
  fit <- fit_mm(d, ref, outcome, name = label, ...)
  V <- robust_vcov(fit, d)
  sm <- summarise_fit(fit, V, d, post, label)
  list(fit = fit, V = V, sm = sm)
}

# ---------- primary ----------
dp <- d_all[first == 1]
dacc <- dp[end == 1 & !is.na(acc)]
dpf <- dp[!is.na(y_clear)]
log_("primary accuracy rows %d; pass/fail rows %d", nrow(dacc), nrow(dpf))

A <- run_mm(dacc, REF_MAIN, POST, "acc", "primary LMM accuracy")
res$theta_acc <- A$sm$theta
res$delta_acc <- A$sm$delta
hyp <- hyp_table(A$sm, "acc")
if (all(c(H1, H2) %in% A$sm$theta$group)) {
  b <- fixef(A$fit)
  L <- c(theta_L(b, H1, POST), theta_L(b, H2, POST))
  r <- contrast(b, A$V, L, uniqueN(dacc$pid) - 1)
  hyp[[length(hyp) + 1]] <- data.table(hypothesis = "H2", contrast = "theta Q3>Q2 + theta Q2>Q3 = 0", est = r$est, se = r$se,
                                       p = r$p, p_tost = NA, ci90_lo = NA, ci90_hi = NA, verdict = ifelse(r$p < 0.05, "asymmetric", "symmetry not rejected"))
}
P_acc <- run_mm(dacc, -3, POST, "acc", "pre-trend LMM accuracy (ref -3)")
res$pretrend_acc <- pretrend(P_acc$fit, P_acc$V, dacc, "accuracy", "acc")
res$honest_acc <- rbindlist(lapply(GROUPS, function(g) honest(fixef(P_acc$fit), P_acc$V, g, uniqueN(dacc$pid) - 1)))
res$delta_acc_ref3 <- P_acc$sm$delta
rm(P_acc); invisible(gc())

guard("pass/fail GLMM", {
B <- run_mm(dpf, REF_MAIN, POST, "y_clear", "primary GLMM pass/fail")
res$theta_pf <- B$sm$theta[, `:=`(OR = exp(est), OR_lo = exp(est - qt(0.975, df) * se), OR_hi = exp(est + qt(0.975, df) * se))]
res$delta_pf <- B$sm$delta
hyp <- c(hyp, hyp_table(B$sm, "pf"))
res$ame_pf <- rbindlist(lapply(GROUPS, function(g) ame(B$fit, B$V, dpf, g, POST)))
P_pf <- run_mm(dpf, -3, POST, "y_clear", "pre-trend GLMM pass/fail (ref -3)")
res$pretrend_pf <- pretrend(P_pf$fit, P_pf$V, dpf, "pass/fail", "pf")
res$honest_pf <- rbindlist(lapply(GROUPS, function(g) honest(fixef(P_pf$fit), P_pf$V, g, uniqueN(dpf$pid) - 1)))
rm(P_pf); invisible(gc())
})
res$hypotheses <- rbindlist(hyp)
B <- NULL; invisible(gc())

# exploratory pairs: Holm across reported non-confirmatory groups
holm <- function(th) {
  th <- copy(th)
  th[, role := ifelse(group %in% c(H1, H2), "confirmatory", "exploratory")]
  th[role == "exploratory", p_holm := p.adjust(p, "holm")]
  th
}
res$theta_acc <- holm(res$theta_acc)
if (!is.null(res$theta_pf)) res$theta_pf <- holm(res$theta_pf)

# pass/fail sensitivity: late (>= 50% of duration) restarts/quits count as fails
guard("sensitivity", {
dsens <- dp[!is.na(y_sens)]
S <- run_mm(dsens, REF_MAIN, POST, "y_sens", "sensitivity GLMM late restarts/quits = fail")
res$theta_pf_sens <- S$sm$theta[, OR := exp(est)]
rm(S); invisible(gc())
})

# ---------- robustness ----------
rob <- list(primary = A$sm$theta[, .(model, group, players, est, se, p)])
rm(A); invisible(gc())

# (a) fixed-effect analogue (sim.py estimator): within-player intercept + practice slope, month FE, CR1 by player
fe <- function(d, y, ref, post, label, slope = "lpr", gcol = "g") {
  add_gk(d, ref, gcol)
  f <- as.formula(sprintf("%s ~ stars + accr + gk | pid[%s] + month", y, slope))
  m <- feols(f, d, cluster = ~pid, nthreads = 2)
  b <- coef(m)
  V <- vcov(m)
  df <- uniqueN(d$pid) - 1
  th <- rbindlist(lapply(intersect(GROUPS, unique(d[[gcol]])), function(g) {
    L <- theta_L(b, g, post)
    if (is.null(L)) return(NULL)
    cbind(model = label, group = g, players = uniqueN(d$pid[d[[gcol]] == g]), contrast(b, V, L, df))
  }))
  list(theta = th, rss = sum(resid(m)^2), m = m)
}
guard("(a)", {
rob$a_acc <- fe(dacc, "acc", REF_MAIN, POST, "(a) FE analogue, accuracy")$theta
rob$a_pf <- fe(dpf, "y_clear", REF_MAIN, POST, "(a) FE analogue, pass/fail LPM")$theta[, `:=`(est = 100 * est, se = 100 * se)]
})

# (b) practice curve: power (1+n)^-c vs exponential exp(-n/tau); shape profiled on the FE analogue, then LMM by ML
guard("(b)", {
shape <- function(fam, par) if (fam == "power") -(1 + dacc$n)^(-par) else -exp(-dacc$n / par)
grid <- list(power = c(0.05, 0.1, 0.2, 0.35, 0.5, 0.75, 1), exponential = c(250, 500, 1000, 2000, 4000, 8000, 16000))
prof <- rbindlist(lapply(names(grid), function(fam) rbindlist(lapply(grid[[fam]], function(par) {
  dacc[, xpr := shape(fam, par)]
  data.table(family = fam, par = par, rss = fe(dacc, "acc", REF_MAIN, POST, "", slope = "xpr")$rss)
}))))
res$practice_profile <- prof
best <- prof[, .SD[which.min(rss)], by = family]
bfits <- rbindlist(lapply(c("log", best$family), function(fam) {
  if (fam == "log") dacc[, xpr := lpr] else dacc[, xpr := shape(fam, best[family == fam, par])]
  fit <- fit_mm(dacc, REF_MAIN, "acc", slope = "xpr", REML = FALSE, name = sprintf("(b) ML %s", fam))
  V <- robust_vcov(fit, dacc)
  sm <- summarise_fit(fit, V, dacc, POST, sprintf("(b) practice %s%s", fam, if (fam == "log") " (primary, ML)" else sprintf(" (par %g)", best[family == fam, par])))
  sm$theta[, AIC := AIC(fit)]
}))
bfits[, best_by_AIC := AIC == min(AIC[!grepl("log", model)]) & !grepl("log", model)]
rob$b <- bfits
dacc[, xpr := NULL]
invisible(gc())
})

# (c) map random effects instead of star ratings (sandwich treats map BLUPs as known offsets)
guard("(c)", {
fit <- fit_mm(dacc, REF_MAIN, "acc", map_re = TRUE, name = "(c) LMM map RE")
V <- robust_vcov(fit, dacc)
rob$c <- summarise_fit(fit, V, dacc, POST, "(c) map random effects")$theta
rm(fit, V); invisible(gc())
})

# (d) Sun-Abraham interaction-weighted: cohort (switch quarter) x bin per group, player FE + slope, month FE.
# Controls are other cohorts' not-yet-switched (reference-window) rows; weights = cohort share of players per bin.
sunab_iw <- function(d, y, label) {
  rbindlist(lapply(GROUPS, function(g) {
    gg <- g
    dg <- d[d$g == gg]
    if (!nrow(dg)) return(NULL)
    lv <- dg[, sprintf("%s|%+d", cohort, k)]
    lv[dg$k %in% REF_MAIN] <- "ref"
    if (!any(lv == "ref")) return(NULL) # group with no reference-window rows (e.g. a lone switcher): not estimable
    dg[, ck := relevel(factor(lv), "ref")]
    m <- tryCatch(feols(as.formula(sprintf("%s ~ stars + accr + ck | pid[lpr] + month", y)), dg, cluster = ~pid, nthreads = 2),
                  error = function(e) NULL)
    if (is.null(m)) return(NULL)
    b <- coef(m)
    V <- vcov(m)
    w <- dg[k %in% POST, .(np = uniqueN(pid)), by = .(cohort, k)]
    w[, nm := sprintf("ck%s|%+d", cohort, k)]
    w <- w[nm %in% names(b)]
    w[, wt := np / sum(np), by = k][, wt := wt / uniqueN(k)] # cohort shares within bin, bins averaged
    L <- setNames(w$wt, w$nm)
    cbind(model = label, group = g, players = uniqueN(dg$pid), contrast(b, V, L, uniqueN(dg$pid) - 1))
  }))
}
guard("(d)", {
rob$d_acc <- sunab_iw(dacc, "acc", "(d) Sun-Abraham IW, accuracy")
rob$d_pf <- sunab_iw(dpf, "y_clear", "(d) Sun-Abraham IW, pass/fail LPM")[, `:=`(est = 100 * est, se = 100 * se)]
})

# (e) contamination windows ±4 and ±12 weeks (reference and post windows move; observation window stays ±28)
guard("(e)", {
for (w in c("w4", "w12")) {
  r <- run_mm(dacc, WINDOWS[[w]]$ref, WINDOWS[[w]]$post, "acc", sprintf("(e) window %s accuracy", w))
  rob[[paste0("e_acc_", w)]] <- r$sm$theta
  rm(r); invisible(gc())
  if (!QUICK) {
    r <- run_mm(dpf, WINDOWS[[w]]$ref, WINDOWS[[w]]$post, "y_clear", sprintf("(e) window %s pass/fail", w))
    rob[[paste0("e_pf_", w)]] <- r$sm$theta
    rm(r); invisible(gc())
  }
}
})

# (f) all switches stacked, event random intercept added, clustered by player
guard("(f)", {
dst <- d_all[end == 1 & !is.na(acc)]
r <- run_mm(dst, REF_MAIN, POST, "acc", "(f) all switches stacked, accuracy", ev_re = TRUE)
rob$f_acc <- r$sm$theta
rm(r, dst); invisible(gc())
if (!QUICK) {
  dst <- d_all[!is.na(y_clear)]
  r <- run_mm(dst, REF_MAIN, POST, "y_clear", "(f) all switches stacked, pass/fail", ev_re = TRUE)
  rob$f_pf <- r$sm$theta
  rm(r, dst); invisible(gc())
}
})

# (g) standalone vs PC platform kept separate (event's modal platform on the new headset)
guard("(g)", {
dacc[, g2 := paste(g, plat_ev, sep = "@")]
G2 <- unique(dacc[g != "other", g2])
fit <- fit_mm(dacc, REF_MAIN, "acc", gcol = "g2", name = "(g) LMM by platform")
V <- robust_vcov(fit, dacc)
rob$g <- summarise_fit(fit, V, dacc, POST, "(g) platform separate", groups = G2, gcol = "g2")$theta
rm(fit, V); invisible(gc())
})

res$robustness <- rbindlist(rob, fill = TRUE)

# ---------- PB arm and selection check ----------
if (file.exists(file.path(out, "pb_analysis.csv.gz"))) guard("PB arm", {
  pb <- fread(file.path(out, "pb_analysis.csv.gz"), colClasses = list(character = c("lb", "ev", "month", "cohort")))
  pbev <- fread(file.path(out, "pb_events.csv"), colClasses = list(character = "ev"))
  pbg <- fread(file.path(out, "pb_pairs.csv"))
  pb[, g := setNames(pbg$model_group, pbg$pair)[pair]]
  pb <- pb[first == 1 & !is.na(acc)]
  pb[pbev, optin := i.optin, on = "ev"]
  pb[, `:=`(month = factor(month), pid = factor(pid))]
  log_("PB arm rows %d, players %d, opt-in players %d", nrow(pb), uniqueN(pb$pid), uniqueN(pb[optin == 1, pid]))
  if (uniqueN(pb$pid) < 10) stop(sprintf("only %d PB-arm switch events; not estimable", uniqueN(pb$pid)))
  r <- run_mm(pb, REF_MAIN, POST, "acc", "PB arm LMM accuracy")
  res$pb_theta <- r$sm$theta
  rm(r); invisible(gc())
  if (uniqueN(pb$optin) == 2) {
    pb[, gopt := ifelse(optin == 1, "optin", "non-optin")]
    fit <- fit_mm(pb, REF_MAIN, "acc", gcol = "gopt", name = "PB arm by opt-in")
    V <- robust_vcov(fit, pb)
    b <- fixef(fit)
    Ld <- c(theta_L(b, "optin", POST), -theta_L(b, "non-optin", POST))
    sel <- cbind(measure = "PB-arm theta, opt-in minus non-opt-in", contrast(b, V, Ld, uniqueN(pb$pid) - 1))
    lvl <- pb[k %in% REF_MAIN, .(pre_acc = mean(acc)), by = .(pid, optin)]
    rk <- unique(pbev[first == 1, .(pid = factor(pid), optin, rank)])
    tl <- t.test(pre_acc ~ optin, lvl)
    tr <- t.test(rank ~ optin, rk)
    res$selection <- rbind(sel,
      data.table(measure = "pre-switch accuracy (ref bins), opt-in minus non", est = diff(tl$estimate), se = tl$stderr, df = tl$parameter, p = tl$p.value),
      data.table(measure = "current rank, opt-in minus non", est = diff(tr$estimate), se = tr$stderr, df = tr$parameter, p = tr$p.value))
    rm(fit, V); invisible(gc())
  }
})

# ---------- save ----------
res$convergence <- rbindlist(conv, fill = TRUE)
for (nm in names(res)) if (!is.null(res[[nm]]) && nrow(res[[nm]])) fwrite(res[[nm]], file.path(out, "tables", paste0(nm, ".csv")))

# event-study figures
for (oc in c("acc", "pf")) {
  dl <- res[[paste0("delta_", oc)]]
  png(file.path(out, "figs", sprintf("event_study_%s.png", oc)), 1400, 300 * ceiling(length(GROUPS) / 3) + 100, res = 120)
  par(mfrow = c(ceiling(length(GROUPS) / 3), 3), mar = c(4, 4, 2.5, 1))
  for (g in GROUPS) {
    x <- dl[group == g][order(k)]
    if (!nrow(x)) next
    rng <- range(c(x$est - 1.96 * x$se, x$est + 1.96 * x$se, 0))
    plot(x$k, x$est, ylim = rng, pch = 19, xlab = "4-week bin (0 = first on new headset)",
         ylab = if (oc == "acc") "accuracy, pp" else "log-odds clear", main = paste(g, if (BLIND) "[BLINDED]" else ""))
    arrows(x$k, x$est - 1.96 * x$se, x$k, x$est + 1.96 * x$se, angle = 90, code = 3, length = 0.02)
    abline(h = 0, lty = 2)
    rect(-6.5, par("usr")[3], -2.5, par("usr")[4], col = adjustcolor("grey", 0.2), border = NA)
    rect(1.5, par("usr")[3], 5.5, par("usr")[4], col = adjustcolor("steelblue", 0.15), border = NA)
  }
  dev.off()
}
log_("analysis done in %.1f min", as.numeric(difftime(Sys.time(), t0, units = "mins")))
