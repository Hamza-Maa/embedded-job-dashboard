# Offres systèmes embarqués

Tableau de bord de recherche d'emploi (embarqué, IoT/BLE, vision/edge AI, FPGA/PCB), noté selon le CV et le PFE BLE Mesh.

- `index.html` : le tableau de bord (filtres, score, suivi des candidatures, recherches prêtes).
- `fetch_jobs.py` : récupère les offres (Remotive, Arbeitnow, Remote OK, Jobicy, pages carrière Greenhouse/Lever) et écrit `jobs.json`.
- `.github/workflows/refresh.yml` : lance le script trois fois par jour (06 h 17, 12 h 47 et 18 h 17, heure de Tunis) et publie sur GitHub Pages.

Mise en ligne : pousser le dépôt, Settings → Pages → Source « GitHub Actions », puis Actions → « Refresh jobs and deploy » → Run workflow.
