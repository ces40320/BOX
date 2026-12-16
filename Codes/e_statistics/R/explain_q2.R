# W3-2 evidence for E1/E2 (LMM_Q2_PLAN §0): how random-effect choices change section/hand SEs.
#   Rscript explain_q2.R --input CSV --dv COL --out CSV
suppressPackageStartupMessages({library(lme4); library(lmerTest); library(emmeans)})
argv <- commandArgs(trailingOnly = TRUE); a <- list()
for (i in seq(1, length(argv), 2)) a[[sub("^--", "", argv[i])]] <- argv[i + 1]
options(contrasts = c("contr.sum", "contr.poly")); emm_options(lmerTest.limit = Inf)
d <- read.csv(a$input, stringsAsFactors = FALSE)
d$tempo_bpm <- factor(as.character(d$tempo_bpm), levels = c("10", "16"))
d$load_level <- factor(d$load_level, levels = c("light", "heavy"))
d$section <- factor(d$section, levels = c("AB", "BC", "CA")); d$hand <- factor(d$hand, levels = c("L", "R"))
d$tempo_c <- ifelse(d$tempo_bpm == "16", 0.5, -0.5); d$load_c <- ifelse(d$load_level == "heavy", 0.5, -0.5)
FX <- "tempo_bpm * load_level * section + hand + hand:section + height_z + bodymass_z"
specs <- list(
  E1_full          = "(1|sub) + (1|sub:cond) + (1|sub:section) + (1|sub:hand) + (1|sub:cond_seg)",
  E1_no_sub_hand   = "(1|sub) + (1|sub:cond) + (1|sub:section) + (1|sub:cond_seg)",
  E1_no_both       = "(1|sub) + (1|sub:cond) + (1|sub:cond_seg)",
  E2_slopes_v01    = "(1 + load_c + tempo_c|sub) + (1|sub:cond) + (1|sub:section) + (1|sub:hand) + (1|sub:cond_seg)")
rows <- list()
for (nm in names(specs)) {
  m <- suppressMessages(suppressWarnings(lmer(as.formula(paste(a$dv, "~", FX, "+", specs[[nm]])), data = d, REML = TRUE)))
  cs <- as.data.frame(contrast(emmeans(m, ~section), method = list("BC - AB" = c(-1, 1, 0), "CA - AB" = c(-1, 0, 1))))
  ch <- as.data.frame(contrast(emmeans(m, ~hand), method = list("R - L" = c(-1, 1))))
  cl <- as.data.frame(contrast(emmeans(m, ~load_level), method = list("heavy - light" = c(-1, 1))))
  x <- rbind(cs, ch, cl)
  vc <- as.data.frame(VarCorr(m))
  rows[[nm]] <- data.frame(model = nm, singular = isSingular(m), AIC_REML = AIC(m),
    contrast = x$contrast, estimate = x$estimate, SE = x$SE, df = x$df,
    var_sub = sum(vc$vcov[vc$grp == "sub" & is.na(vc$var2) & vc$var1 == "(Intercept)"]),
    slope_corr = paste(round(vc$sdcor[!is.na(vc$var2)], 2), collapse = ";"))
}
write.csv(do.call(rbind, rows), a$out, row.names = FALSE); cat("done\n")
