#!/usr/bin/env python3
"""Build the illustrated DevOps report.

    python3 docs/report/build_report.py
        -> docs/report/DevOps-Report-Illustrated.html
        -> docs/DevOps-Report-Illustrated.pdf   (via headless Chrome, if available)

All diagrams and charts are inline SVG drawn here from the measured data,
so the report can be regenerated after edits. Screenshots live in img/.
"""
import pathlib
import shutil
import subprocess

HERE = pathlib.Path(__file__).resolve().parent
HTML = HERE / "DevOps-Report-Illustrated.html"
PDF = HERE.parent / "DevOps-Report-Illustrated.pdf"

# Chart palette (validated: categorical slots 1-2, light surface).
BLUE, ORANGE = "#257de0", "#f47230"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
GOOD, BAD = "#0a7d2c", "#c62828"

# --------------------------------------------------------------------------
# SVG helpers
# --------------------------------------------------------------------------

def box(x, y, w, h, title, sub="", fill="#f6f8fb", stroke="#c9d3e0", tcolor=INK, r=8, bold=True):
    t = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}"/>'
    cy = y + h / 2 + (0 if not sub else -6)
    t += f'<text x="{x + w / 2}" y="{cy + 4}" text-anchor="middle" font-size="12.5" font-weight="{700 if bold else 400}" fill="{tcolor}">{title}</text>'
    if sub:
        t += f'<text x="{x + w / 2}" y="{cy + 20}" text-anchor="middle" font-size="10.5" fill="{INK2}">{sub}</text>'
    return t


def arrow(x1, y1, x2, y2, label="", color="#7a8799", dashed=False, lx=None, ly=None, anchor="middle"):
    dash = ' stroke-dasharray="5 4"' if dashed else ""
    t = f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="1.6"{dash} marker-end="url(#ah)"/>'
    if label:
        lx = (x1 + x2) / 2 if lx is None else lx
        ly = (y1 + y2) / 2 - 6 if ly is None else ly
        t += f'<text x="{lx}" y="{ly}" text-anchor="{anchor}" font-size="10" fill="{INK2}">{label}</text>'
    return t


def svg(w, h, body, label):
    return (f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="{label}" '
            f'font-family="DejaVu Sans, Arial, sans-serif" xmlns="http://www.w3.org/2000/svg">'
            '<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            '<path d="M0,0 L10,5 L0,10 z" fill="#7a8799"/></marker></defs>'
            f'{body}</svg>')


def pod(x, y, label, fill, stroke, disk=False):
    t = f'<rect x="{x}" y="{y}" width="46" height="34" rx="6" fill="{fill}" stroke="{stroke}"/>'
    t += f'<text x="{x + 23}" y="{y + 15}" text-anchor="middle" font-size="9.5" font-weight="700" fill="{INK}">{label}</text>'
    if disk:
        t += (f'<ellipse cx="{x + 23}" cy="{y + 22}" rx="9" ry="2.6" fill="#fff" stroke="{stroke}"/>'
              f'<path d="M{x + 14},{y + 22} v6 a9,2.6 0 0 0 18,0 v-6" fill="#fff" stroke="{stroke}"/>')
    return t

# --------------------------------------------------------------------------
# Figure 1: architecture
# --------------------------------------------------------------------------

def fig_architecture():
    b = ""
    # top row: source -> CI
    b += box(10, 24, 104, 48, "Developer", "git push")
    b += arrow(114, 48, 148, 48)
    b += box(150, 24, 104, 48, "GitHub", "repo + webhook")
    b += arrow(254, 48, 300, 48)
    b += box(302, 24, 128, 48, "Cloudflare", "tunnel (HTTPS)")
    b += arrow(430, 48, 476, 48)
    # Jenkins
    b += f'<rect x="478" y="10" width="312" height="196" rx="10" fill="#eef4fc" stroke="{BLUE}"/>'
    b += f'<text x="494" y="32" font-size="13" font-weight="700" fill="{INK}">Jenkins pipeline</text>'
    stages = ["1  Checkout  (tag = git SHA)", "2  Tests  controller | worker | client",
              "3  Build 3 images", "4  Secrets from Vault", "5  Push to Docker Hub",
              "6  Deploy with Ansible + smoke test"]
    for i, s in enumerate(stages):
        y = 46 + i * 25
        b += f'<rect x="494" y="{y}" width="280" height="20" rx="4" fill="#fff" stroke="#c9d3e0"/>'
        b += f'<text x="504" y="{y + 14}" font-size="10.5" fill="{INK}">{s}</text>'
    # Vault
    b += box(302, 120, 128, 54, "Vault", "AppRole, 20-min token", fill="#fff8ec", stroke="#e8c07a")
    b += f'<line x1="430" y1="147" x2="476" y2="147" stroke="#7a8799" stroke-width="1.6" marker-start="url(#ah)" marker-end="url(#ah)"/>'
    # Docker Hub
    b += box(586, 236, 150, 48, "Docker Hub", "dos-*:&lt;sha&gt;")
    b += arrow(661, 206, 661, 234, "push", lx=676, ly=224, anchor="start")
    # cluster
    b += f'<rect x="10" y="226" width="520" height="214" rx="10" fill="#f7faf7" stroke="#9cc5a4"/>'
    b += f'<text x="26" y="248" font-size="13" font-weight="700" fill="{INK}">minikube (Kubernetes 1.37)</text>'
    b += arrow(586, 260, 532, 260, "pull", ly=254)
    b += arrow(540, 206, 470, 224, "deploy", lx=462, ly=216, anchor="end")
    # ns dos
    b += f'<rect x="24" y="258" width="360" height="170" rx="8" fill="#fff" stroke="#cfe0d2"/>'
    b += f'<text x="34" y="276" font-size="10.5" fill="{INK2}">namespace dos</text>'
    for i in range(2):
        b += pod(34 + i * 52, 288, "GUI", "#eaf2fd", BLUE)
    b += f'<rect x="138" y="288" width="46" height="34" rx="6" fill="none" stroke="{BLUE}" stroke-dasharray="4 3"/>'
    b += f'<text x="161" y="309" text-anchor="middle" font-size="9.5" fill="{INK2}">…5</text>'
    b += f'<text x="34" y="338" font-size="10" fill="{INK2}">nginx + React · HPA 2–5 · :30080</text>'
    b += pod(232, 288, "ctrl", "#fff3ea", ORANGE, disk=True)
    b += f'<text x="232" y="338" font-size="10" fill="{INK2}">controller · SQLite</text>'
    for i in range(3):
        b += pod(34 + i * 52, 352, f"w-{i}", "#eef8f1", "#2e8b57", disk=True)
    b += f'<rect x="190" y="352" width="46" height="34" rx="6" fill="none" stroke="#2e8b57" stroke-dasharray="4 3"/>'
    b += f'<text x="213" y="373" text-anchor="middle" font-size="9.5" fill="{INK2}">…8</text>'
    b += f'<text x="34" y="402" font-size="10" fill="{INK2}">storage workers · StatefulSet · volume each · HPA 3–8</text>'
    b += f'<text x="34" y="418" font-size="10" fill="{INK2}">every 1 MiB chunk stored on 2 workers</text>'
    # ns logging
    b += f'<rect x="396" y="258" width="122" height="96" rx="8" fill="#fff" stroke="#cfe0d2"/>'
    b += f'<text x="406" y="276" font-size="10.5" fill="{INK2}">namespace logging</text>'
    b += box(408, 288, 98, 40, "Filebeat", "", fill="#f3f0fd", stroke="#8b7be8", bold=True)
    # ELK
    b += f'<rect x="548" y="306" width="242" height="134" rx="10" fill="#f3f0fd" stroke="#8b7be8"/>'
    b += f'<text x="562" y="328" font-size="13" font-weight="700" fill="{INK}">ELK (Docker on host)</text>'
    for i, (n, d) in enumerate([("Logstash", "parse, drop noise"), ("Elasticsearch", "daily indices"), ("Kibana", "dashboard")]):
        y = 338 + i * 32
        b += f'<rect x="562" y="{y}" width="214" height="26" rx="5" fill="#fff" stroke="#c9c0f3"/>'
        b += f'<text x="572" y="{y + 17}" font-size="10.5" font-weight="700" fill="{INK}">{n}</text>'
        b += f'<text x="676" y="{y + 17}" font-size="9.5" fill="{INK2}">{d}</text>'
    b += arrow(506, 308, 560, 350, "logs", lx=526, ly=342, anchor="end")
    # browser
    b += f'<text x="34" y="462" font-size="10.5" fill="{INK2}">Browser → http://&lt;minikube ip&gt;:30080 → GUI pods → controller → workers</text>'
    return svg(800, 470, b, "Architecture: GitHub webhook to Jenkins, Vault and Docker Hub, deploy to minikube, logs to ELK")

# --------------------------------------------------------------------------
# Figure 2: pipeline timeline (build #8, measured in Jenkins Stage View)
# --------------------------------------------------------------------------

def fig_pipeline():
    rows = [("Checkout", 0, 2, "2 s"),
            ("Test: controller", 2, 7, "5 s"),
            ("Test: worker", 2, 8, "6 s"),
            ("Test: client", 2, 8, "6 s"),
            ("Build images", 8, 12, "4 s"),
            ("Push to Docker Hub", 12, 43, "31 s"),
            ("Deploy (Ansible) + smoke test", 43, 115, "72 s")]
    L, R, T = 210, 770, 14
    scale = (R - L) / 120
    rh = 30
    b = ""
    for s in range(0, 121, 20):
        x = L + s * scale
        b += f'<line x1="{x}" y1="{T - 8}" x2="{x}" y2="{T + rh * len(rows)}" stroke="{GRID}"/>'
        b += f'<text x="{x}" y="{T + rh * len(rows) + 16}" text-anchor="middle" font-size="10" fill="{INK2}">{s} s</text>'
    for i, (name, a, z, lab) in enumerate(rows):
        y = T + i * rh + 7
        x0, x1 = L + a * scale, L + z * scale
        w = x1 - x0
        b += f'<text x="{L - 10}" y="{y + 12}" text-anchor="end" font-size="11" fill="{INK}">{name}</text>'
        b += (f'<path d="M{x0},{y} h{w - 4} a4,4 0 0 1 4,4 v8 a4,4 0 0 1 -4,4 h-{w - 4} z" fill="{BLUE}"/>')
        b += f'<text x="{x1 + 6}" y="{y + 12}" font-size="10.5" fill="{INK}">{lab}</text>'
    return svg(800, T + rh * len(rows) + 26, b, "Pipeline stage timeline of build 8: about 2 minutes from push to verified deployment")

# --------------------------------------------------------------------------
# Figure 3: rolling update keeps a copy of every chunk online
# --------------------------------------------------------------------------

def fig_rolling():
    steps = ["Before", "worker-2 replaced", "worker-1 replaced", "worker-0 replaced"]
    new = [set(), {2}, {1, 2}, {0, 1, 2}]
    b = ""
    for s, title in enumerate(steps):
        x = 10 + s * 196
        b += f'<text x="{x + 88}" y="16" text-anchor="middle" font-size="11" font-weight="700" fill="{INK}">{title}</text>'
        for w in range(3):
            y = 26 + w * 44
            replacing = s > 0 and w == min(new[s]) and w not in new[s - 1]
            fill, stroke = ("#eaf2fd", BLUE) if w in new[s] else ("#f2f2f2", "#9e9e9e")
            b += f'<rect x="{x + 18}" y="{y}" width="140" height="36" rx="6" fill="{fill}" stroke="{stroke}"/>'
            b += f'<text x="{x + 28}" y="{y + 15}" font-size="10" font-weight="700" fill="{INK}">worker-{w}</text>'
            b += f'<text x="{x + 28}" y="{y + 29}" font-size="9.5" fill="{INK2}">{"new version" if w in new[s] else "old version"}</text>'
            # chunk A lives on worker-0 and worker-2
            if w in (0, 2):
                b += f'<rect x="{x + 126}" y="{y + 9}" width="22" height="18" rx="3" fill="{ORANGE}"/>'
                b += f'<text x="{x + 137}" y="{y + 22}" text-anchor="middle" font-size="9.5" font-weight="700" fill="#fff">A</text>'
        if s < 3:
            b += arrow(x + 162, 92, x + 208, 92)
    return svg(800, 162, b, "Rolling update replaces one worker at a time so one copy of every chunk stays online")

# --------------------------------------------------------------------------
# Figure 4: HPA scaling timeline (measured, sampled every ~30 s)
# --------------------------------------------------------------------------

WORKERS = [(0, 3), (30, 3), (60, 4), (90, 4), (120, 6), (150, 8), (180, 8), (190, 8),
           (346, 7), (438, 6), (531, 5), (593, 4), (686, 3)]
GUI = [(0, 2), (30, 3), (60, 3), (90, 3), (120, 5), (150, 5), (180, 5), (190, 5), (407, 2)]
END = 720


def fig_hpa():
    L, R, T, B = 60, 690, 40, 250
    xs = lambda t: L + t / END * (R - L)
    ys = lambda v: B - v / 9 * (B - T)
    b = ""
    b += f'<rect x="{xs(0)}" y="{T}" width="{xs(190) - xs(0)}" height="{B - T}" fill="#f4f7fb"/>'
    b += f'<text x="{xs(95)}" y="{T + 14}" text-anchor="middle" font-size="10.5" fill="{INK2}">load test running (16 download loops)</text>'
    for v in range(0, 10, 2):
        b += f'<line x1="{L}" y1="{ys(v)}" x2="{R}" y2="{ys(v)}" stroke="{GRID}"/>'
        b += f'<text x="{L - 8}" y="{ys(v) + 4}" text-anchor="end" font-size="10" fill="{INK2}">{v}</text>'
    for t in range(0, END + 1, 120):
        b += f'<text x="{xs(t)}" y="{B + 16}" text-anchor="middle" font-size="10" fill="{INK2}">{t // 60} min</text>'
    b += f'<line x1="{L}" y1="{B}" x2="{R}" y2="{B}" stroke="#bdbdbd"/>'
    b += f'<text transform="translate(18,{(T + B) / 2}) rotate(-90)" text-anchor="middle" font-size="10" fill="{INK2}">pods</text>'
    # reference: worker max
    b += f'<line x1="{L}" y1="{ys(8)}" x2="{R}" y2="{ys(8)}" stroke="{INK2}" stroke-width="1.5" stroke-dasharray="6 4"/>'
    b += f'<text x="{R - 4}" y="{ys(8) - 5}" text-anchor="end" font-size="10" fill="{INK2}">worker max 8</text>'

    def step(series, color, name):
        pts = series + [(END, series[-1][1])]
        d = f"M{xs(pts[0][0])},{ys(pts[0][1])}"
        for (t0, v0), (t1, v1) in zip(pts, pts[1:]):
            d += f" H{xs(t1)} V{ys(v1)}"
        out = f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2"/>'
        for t, v in series:
            if t == 190:
                continue  # load-stop point, not a sample
            out += f'<circle cx="{xs(t)}" cy="{ys(v)}" r="4" fill="{color}" stroke="#fff" stroke-width="2"/>'
        lv = series[-1][1]
        out += f'<line x1="{R}" y1="{ys(lv)}" x2="{R + 8}" y2="{ys(lv)}" stroke="{color}" stroke-width="2"/>'
        out += f'<text x="{R + 12}" y="{ys(lv) + 4}" font-size="10.5" fill="{INK}">{name}</text>'
        return out

    b += step(GUI, ORANGE, "GUI pods")
    b += step(WORKERS, BLUE, "workers")
    # legend
    b += f'<line x1="{L}" y1="16" x2="{L + 18}" y2="16" stroke="{BLUE}" stroke-width="2"/><text x="{L + 24}" y="20" font-size="10.5" fill="{INK}">workers (HPA 3–8, CPU 60%)</text>'
    b += f'<line x1="{L + 220}" y1="16" x2="{L + 238}" y2="16" stroke="{ORANGE}" stroke-width="2"/><text x="{L + 244}" y="20" font-size="10.5" fill="{INK}">GUI pods (HPA 2–5, CPU 70%)</text>'
    return svg(780, 268, b, "Pods over time during a load test: workers 3 to 8, GUI 2 to 5, then gradual scale-down")

# --------------------------------------------------------------------------
# Figure 5: log pipeline
# --------------------------------------------------------------------------

def fig_logflow():
    items = [("App pods", "JSON on stdout"), ("Filebeat", "adds pod labels"),
             ("Logstash", "parse, drop noise"), ("Elasticsearch", "daily indices"),
             ("Kibana", "11 panels")]
    b = ""
    for i, (t, s) in enumerate(items):
        x = 8 + i * 158
        b += box(x, 8, 140, 50, t, s, fill="#f3f0fd", stroke="#c9c0f3")
        if i < 4:
            b += arrow(x + 140, 33, x + 156, 33)
    return svg(800, 66, b, "Log flow from pods through Filebeat, Logstash and Elasticsearch to Kibana")

# --------------------------------------------------------------------------
# Figure 6: Vault secret flow per build
# --------------------------------------------------------------------------

def fig_vault():
    lanes = [("Jenkins build", 90), ("Vault", 300), ("Docker Hub", 500), ("minikube", 690)]
    top, bot = 34, 262
    b = ""
    for name, x in lanes:
        b += f'<rect x="{x - 62}" y="4" width="124" height="26" rx="6" fill="#f6f8fb" stroke="#c9d3e0"/>'
        b += f'<text x="{x}" y="21" text-anchor="middle" font-size="11.5" font-weight="700" fill="{INK}">{name}</text>'
        b += f'<line x1="{x}" y1="{top}" x2="{x}" y2="{bot}" stroke="#d5dbe3" stroke-dasharray="3 3"/>'
    msgs = [(90, 300, 56, "① AppRole login (role_id + secret_id)"),
            (300, 90, 88, "② token: read-only on secret/cicd/*, expires in 20 min"),
            (90, 300, 120, "③ read kubeconfig + Docker Hub token"),
            (90, 500, 156, "④ docker login --password-stdin, push :sha"),
            (90, 690, 192, "⑤ Ansible / kubectl deploy with the kubeconfig"),
            (90, 300, 228, "⑥ revoke token; workspace (secrets) deleted")]
    for x1, x2, y, lab in msgs:
        b += arrow(x1 + (4 if x2 > x1 else -4), y, x2 - (4 if x2 > x1 else -4), y)
        lx = min(x1, x2) + 10
        b += f'<text x="{lx}" y="{y - 6}" font-size="10.5" fill="{INK}">{lab}</text>'
    b += (f'<text x="0" y="282" font-size="10.5" fill="{INK2}">Jenkins stores only the AppRole credential. Writing secrets or reading Vault\'s admin '
          'area is denied to this token (tested).</text>')
    return svg(800, 290, b, "Per-build secret flow between Jenkins, Vault, Docker Hub and minikube")

# --------------------------------------------------------------------------
# Figure 7: Ansible playbooks and roles
# --------------------------------------------------------------------------

def fig_ansible():
    books = [("deploy.yml", "every build", 30), ("logging.yml", "once", 130), ("vault.yml", "once + after reboot", 214)]
    roles = {"preflight": 10, "k8s_app": 52, "compose_app": 94, "smoke_test": 136,
             "elk": 178, "log_shipping": 220, "vault_config": 262}
    desc = {"preflight": "kubectl works, cluster reachable",
            "k8s_app": "pin image tags, apply, wait for rollouts",
            "compose_app": "alternative target: Docker Compose",
            "smoke_test": "health, GUI, upload → download → compare",
            "elk": "start ELK, index template, import dashboard",
            "log_shipping": "Filebeat DaemonSet, check logs arrive",
            "vault_config": "init/unseal, policy, AppRole, store secrets"}
    links = {"deploy.yml": ["preflight", "k8s_app", "compose_app", "smoke_test"],
             "logging.yml": ["preflight", "elk", "log_shipping"],
             "vault.yml": ["vault_config"]}
    b = ""
    for name, when, y in books:
        b += box(10, y, 170, 48, name, when, fill="#eef4fc", stroke=BLUE)
        for r in links[name]:
            dash = r == "compose_app"
            b += f'<line x1="180" y1="{y + 24}" x2="318" y2="{roles[r] + 16}" stroke="#9aa7b8" stroke-width="1.3"{" stroke-dasharray=\"4 3\"" if dash else ""}/>'
    for r, y in roles.items():
        b += f'<rect x="320" y="{y}" width="130" height="32" rx="6" fill="#fff" stroke="#c9d3e0"/>'
        b += f'<text x="385" y="{y + 20}" text-anchor="middle" font-size="11" font-weight="700" fill="{INK}">{r}</text>'
        b += f'<text x="462" y="{y + 20}" font-size="10.5" fill="{INK2}">{desc[r]}</text>'
    return svg(800, 300, b, "Three Ansible playbooks built from seven roles")

# --------------------------------------------------------------------------
# Page
# --------------------------------------------------------------------------

CSS = """
@page { size: A4; margin: 14mm 13mm; }
* { box-sizing: border-box; }
body { font-family: "DejaVu Sans", Arial, sans-serif; color: #191919; font-size: 9.6pt; line-height: 1.45; margin: 0; }
h1 { font-size: 21pt; margin: 0; letter-spacing: -0.3px; }
h2 { font-size: 13pt; margin: 18pt 0 4pt; padding-bottom: 3pt; border-bottom: 2px solid #257de0; }
h2 .n { color: #257de0; margin-right: 6px; }
h2 { break-after: avoid; }
img.shot.narrow { width: 84%; margin: 0 auto; }
p { margin: 4pt 0; }
.sub { color: #555; font-size: 10.5pt; margin-top: 3pt; }
.authors { margin-top: 8pt; font-size: 10.5pt; }
.authors span { display: inline-block; margin-right: 22px; }
.authors b { font-weight: 700; }
.meta { color: #666; font-size: 9pt; margin-top: 4pt; }
.kpis { display: grid; grid-template-columns: repeat(5, 1fr); gap: 7px; margin: 12pt 0 4pt; }
.kpi { border: 1px solid #d7dee8; border-radius: 8px; padding: 8px 9px; background: #fafcff; }
.kpi .v { font-size: 17pt; font-weight: 700; color: #191919; line-height: 1.1; }
.kpi .l { font-size: 8.4pt; color: #555; margin-top: 3px; }
figure { margin: 8pt 0 6pt; break-inside: avoid; }
figcaption { font-size: 8.6pt; color: #666; margin-top: 3pt; }
figcaption b { color: #191919; }
img.shot { width: 100%; border: 1px solid #d0d0d0; border-radius: 6px; display: block; }
.two { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.lead { font-size: 10pt; }
.hero { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin: 6pt 0; break-inside: avoid; }
.hero > div { border-radius: 8px; padding: 9px 12px; border: 1px solid; }
.hero .bad { border-color: #f0c4c4; background: #fdf5f5; }
.hero .good { border-color: #b9dcc3; background: #f3faf5; }
.hero .v { font-size: 18pt; font-weight: 700; }
.hero .bad .v { color: #c62828; } .hero .good .v { color: #0a7d2c; }
.cards { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.card { border: 1px solid #dde3ea; border-radius: 8px; padding: 8px 10px; break-inside: avoid; background: #fff; }
.card h4 { margin: 0 0 3px; font-size: 10pt; }
.card .fix { color: #0a7d2c; font-weight: 700; }
.card p { margin: 2px 0; font-size: 9pt; }
table { border-collapse: collapse; width: 100%; font-size: 8.8pt; break-inside: avoid; }
th, td { border-bottom: 1px solid #e3e3e3; padding: 4px 6px; text-align: left; vertical-align: top; }
th { color: #555; font-weight: 700; border-bottom: 1.5px solid #bbb; }
.req { display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; }
.req div { border: 1px solid #cfe5d6; background: #f5fbf7; border-radius: 6px; padding: 5px 8px; font-size: 8.9pt; }
.req div::before { content: "✓ "; color: #0a7d2c; font-weight: 700; }
.req div small { display: block; color: #666; font-size: 8pt; }
code { font-family: "DejaVu Sans Mono", monospace; font-size: 8.6pt; background: #f2f4f7; padding: 0 3px; border-radius: 3px; }
.pb { break-before: page; }
"""


def page():
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>DevOps for a Distributed Object Store</title>
<style>{CSS}</style></head><body>

<h1>DevOps for a Distributed Object Store</h1>
<div class="sub">CSE 816: Software Production Engineering · Final project</div>
<div class="authors"><span><b>Jayesh Pandit</b> (IMT2023111)</span><span><b>Sahas Sangal</b> (IMT2023556)</span></div>
<div class="meta">github.com/generator45/DistributedObjStorage · hub.docker.com/u/jayeshpandit</div>

<div class="kpis">
  <div class="kpi"><div class="v">~2 min</div><div class="l">from <code>git push</code> to a tested, verified deployment</div></div>
  <div class="kpi"><div class="v">0 / 155</div><div class="l">requests failed during a full rolling restart</div></div>
  <div class="kpi"><div class="v">3 → 8</div><div class="l">workers added automatically under load</div></div>
  <div class="kpi"><div class="v">7</div><div class="l">Ansible roles behind 3 playbooks</div></div>
  <div class="kpi"><div class="v">1</div><div class="l">credential left in Jenkins; Vault holds the rest</div></div>
</div>

<p class="lead">The application is a small distributed storage system in the style of S3/HDFS. A controller splits every
uploaded file into 1 MiB chunks and stores each chunk on two different workers; a recovery job re-creates copies when a
worker dies or a copy is corrupted. That makes the DevOps work harder than for a stateless web app: every deploy and every
scale-down has to keep a copy of each chunk online. Application internals are in <i>Report.md</i>; this report covers how
it is built, shipped, scaled and observed.</p>

<h2><span class="n">1</span>The whole system</h2>
<figure>{fig_architecture()}
<figcaption><b>Figure 1.</b> A push reaches Jenkins through a GitHub webhook. Jenkins tests, builds and publishes the
images, gets its credentials from Vault, and deploys to Kubernetes with Ansible. Filebeat ships every pod's logs to ELK.</figcaption></figure>

<h2><span class="n">2</span>Push to production in two minutes</h2>
<figure>{fig_pipeline()}
<figcaption><b>Figure 2.</b> Stage timings of build #8 (Jenkins Stage View). The three test jobs run in parallel in throwaway golang / node containers; the Vault stage, added later, takes under 1 s. Each image is tagged with the commit's
short SHA, so every running pod maps to exactly one commit, and rollback is redeploying an older tag.</figcaption></figure>
<p>The deploy stage ends with a smoke test that goes through the GUI like a browser: health check, page load, then
upload a test object, download it, compare the bytes and delete it. A broken build therefore fails in Jenkins, not in
front of a user. The GUI serves <code>index.html</code> with <code>no-cache</code> and versioned assets, so a plain
refresh shows the new version.</p>

<h2><span class="n">3</span>Deploys without downtime</h2>
<figure>{fig_rolling()}
<figcaption><b>Figure 3.</b> Chunk A has copies on worker-0 and worker-2. Workers (a StatefulSet, each with its own volume) are replaced one at a time, and the next waits 15 s until the new pod has re-registered, so one copy of every chunk is always readable. The GUI keeps 2 pods and adds a new one before removing an old one.</figcaption></figure>
<p>Measured with downloads and page loads running continuously while every worker and GUI pod was restarted:</p>
<div class="hero">
  <div class="bad"><div class="v">✗ 2 / 182</div>requests failed with the default rolling update: Kubernetes replaced the next
  worker before the previous one had re-registered, so both copies of a chunk were briefly unreachable.</div>
  <div class="good"><div class="v">✓ 0 / 155</div>requests failed after adding <code>minReadySeconds: 15</code>: each new
  worker registers before the next one is replaced.</div>
</div>

<h2><span class="n">4</span>Scaling under load</h2>
<figure>{fig_hpa()}
<figcaption><b>Figure 4.</b> Horizontal Pod Autoscalers during a load test (samples every ~30 s; the shaded band is the load). Workers went 3 → 8 and
GUI pods 2 → 5 within about 2.5 minutes. After the load stopped, workers were removed one at a time and a reference
object downloaded correctly throughout.</figcaption></figure>
<p>Scaling down is deliberately slow: a removed worker takes its chunk copies with it, the controller declares it dead
after 30 s, and the recovery job re-creates the copies elsewhere. One removal per 90 s means two copies of a chunk can
never disappear together. The limit on throughput is the single controller (SQLite, one writer), which reached its 1-core
limit; new workers take new uploads but existing chunks are not rebalanced.</p>

<h2><span class="n">5</span>Seeing inside: logs and dashboards</h2>
<figure>{fig_logflow()}
<figcaption><b>Figure 5.</b> Log pipeline. Logstash turns the services' JSON logs into fields, tags each line with
its component (controller / worker / GUI), and groups requests by route (<code>/api/v1/objects/{{id}}</code>).</figcaption></figure>
<figure><img class="shot narrow" src="img/kibana-dashboard.jpg" alt="Kibana dashboard">
<figcaption><b>Figure 6.</b> Kibana dashboard during a demo rehearsal. The bursts show a reboot (19:40), two deploys and a
load test. The 7 server errors are uploads that hit a worker in the 30 s before it was declared dead during a rollout;
downloads never failed, because they read the second copy.</figcaption></figure>
<figure><img class="shot" src="img/kibana-routes.jpg" alt="Requests by route">
<figcaption><b>Figure 7.</b> Per-route latency and traffic: chunk writes ~28 ms, chunk reads ~11 ms, uploads ~1.4 s
(two copies of every chunk).</figcaption></figure>
<figure><img class="shot narrow" src="img/gui-dashboard.jpg" alt="Application cluster dashboard">
<figcaption><b>Figure 8.</b> The application's own live dashboard right after a deploy: data health stays "every chunk
has 2 copies" while the two replaced worker IDs (0 chunks left) age out.</figcaption></figure>

<h2><span class="n">6</span>Secrets stay in Vault</h2>
<figure>{fig_vault()}
<figcaption><b>Figure 9.</b> What happens to secrets in every build. The Docker Hub token is piped straight into
<code>docker login</code>; nothing secret reaches the build log or the repository, and rotating the token is one
<code>vault kv put</code>.</figcaption></figure>

<h2><span class="n">7</span>Infrastructure as Ansible roles</h2>
<figure>{fig_ansible()}
<figcaption><b>Figure 10.</b> Each role does one job and is reused across playbooks. The roles use only built-in modules
and are idempotent: re-running <code>logging.yml</code> reports <code>changed=0</code>.</figcaption></figure>

<h2><span class="n">8</span>Problems we hit, and what fixed them</h2>
<div class="cards">
  <div class="card"><h4>Image pulls failed with 401</h4><p>A stale Docker Hub login on the Jenkins host was sent even for
  public images.</p><p><span class="fix">Fix:</span> a private Docker config per build.</p></div>
  <div class="card"><h4>GUI pods crashed at cluster start</h4><p>nginx resolved the controller's address once, before cluster
  DNS was ready, and would keep a stale IP after a redeploy.</p><p><span class="fix">Fix:</span> resolve per request.</p></div>
  <div class="card"><h4>Rolling update lost both copies</h4><p>2 of 182 requests failed while workers restarted.</p>
  <p><span class="fix">Fix:</span> <code>minReadySeconds: 15</code> → 0 of 155 (Figure 3).</p></div>
  <div class="card"><h4>Scale-down could delete data</h4><p>Removing two workers at once could remove both copies of a chunk.</p>
  <p><span class="fix">Fix:</span> one worker per 90 s, longer than detection + recovery.</p></div>
  <div class="card"><h4>Logs without pod names</h4><p>Filebeat read the startup backlog before it knew the pods.</p>
  <p><span class="fix">Fix:</span> autodiscover: read a pod's logs only once it is known.</p></div>
  <div class="card"><h4>Demo machine ran out of memory</h4><p>ELK (3.7 GB, no limits) started at boot next to a 4 GB cluster.</p>
  <p><span class="fix">Fix:</span> hard limits on every container; one script starts everything in a memory-safe order.</p></div>
</div>

<h2><span class="n">9</span>What we simplified, and what production would use</h2>
<table>
<tr><th>Here</th><th>Why it is acceptable here</th><th>In production</th></tr>
<tr><td>Vault: no TLS, 1 unseal key, file storage</td><td>loopback only, single user</td><td>TLS, 3-of-5 or auto-unseal, Raft storage, root token revoked</td></tr>
<tr><td>Elasticsearch / Kibana security off</td><td>bound to localhost and the minikube network only</td><td>xpack security with TLS, users and API keys</td></tr>
<tr><td>Cloudflare quick tunnel for the webhook</td><td>no account or router ports; URL printed by the start script</td><td>named tunnel / static domain, or a reachable CI server</td></tr>
<tr><td>Jenkins in the <code>docker</code> group</td><td>common in labs</td><td>dedicated agents, rootless Docker or Kaniko</td></tr>
<tr><td>Single controller with SQLite</td><td>the application's design</td><td>replicated metadata store (etcd, Postgres)</td></tr>
</table>

<h2><span class="n">10</span>Requirements covered</h2>
<div class="req">
  <div>Push triggers Jenkins<small>GitHub webhook, GITScm hook trigger</small></div>
  <div>Automated tests<small>Go race tests + client build, in parallel</small></div>
  <div>Images on Docker Hub<small>jayeshpandit/dos-*:&lt;sha&gt;</small></div>
  <div>Deployed to Kubernetes<small>Ansible, verified by smoke test</small></div>
  <div>Visible on refresh<small>no-cache page, versioned assets</small></div>
  <div>Logs in ELK + Kibana<small>Figures 5–7</small></div>
  <div>Vault<small>AppRole, 20-min read-only tokens</small></div>
  <div>Ansible roles<small>7 roles, 3 playbooks</small></div>
  <div>Kubernetes HPA<small>workers 3–8, GUI 2–5</small></div>
  <div>Live patching<small>0 / 155 failed during rollout</small></div>
  <div>Docker Compose<small>app, ELK and tunnel stacks</small></div>
  <div>Domain-specific<small>distributed storage (Big Data)</small></div>
</div>

</body></html>"""


def main():
    HTML.write_text(page(), encoding="utf-8")
    print(f"wrote {HTML}")
    chrome = shutil.which("google-chrome") or shutil.which("chromium")
    if chrome:
        subprocess.run([chrome, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                        f"--print-to-pdf={PDF}", HTML.as_uri()], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(f"wrote {PDF}")


if __name__ == "__main__":
    main()
