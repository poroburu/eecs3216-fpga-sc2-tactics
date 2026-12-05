# Final report (4 pages, LaTeX)

- [report.pdf](report.pdf), built from [main.tex](main.tex)
- Page layout follows the November 28, 2026 announcement: p.1 title, tier and names; p.2 abstract,
  introduction and sources; p.3 hardware design and simulation; p.4 results, Quartus numbers, challenges.
- Every number comes from [../results.md](../results.md), [../report-evidence.md](../report-evidence.md)
  and [../evidence/](../evidence/). If the RTL changes, recompile and update Table 1 first.
- [../reproduce.md](../reproduce.md) gives the commands that regenerate Table 1 and Table 2.
- If the video goes in the zip as a link, set `\videourl` near the top of `main.tex`.

Build (TeX Live or TinyTeX; needs tikz, titlesec, booktabs, tabularx, caption):

```
cd docs/report && latexmk -pdf main.tex && cp main.pdf report.pdf
```

Then package with `tools/package_submission.sh docs/report/report.pdf <video>`.
