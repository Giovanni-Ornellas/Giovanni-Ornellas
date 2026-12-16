"""Gera um SVG animado: um robozinho percorre o gráfico de contribuições e coleta os dias com contribuição.

No lugar da cobrinha clássica, um robô móvel visto de cima (rodas, LiDAR girando) planeja a rota pela grade:
vai sempre ao dia aceso mais próximo, andando em L pelos corredores, gira no lugar nas esquinas e, ao chegar,
"lê" o quadrado com um pulso de varredura e o apaga. A animação é CSS dentro do SVG (o GitHub mostra SVG animado
em <img>) e se repete.

Os dados vêm do calendário público do perfil (inclui as contribuições privadas quando o perfil as mostra).
Só biblioteca padrão: roda direto numa GitHub Action sem instalar nada.

Uso:
  python3 -I ferramentas/robo_contribuicoes.py --usuario Giovanni-Ornellas --tema escuro --saida dist/robo-escuro.svg
  python3 -I ferramentas/robo_contribuicoes.py --html calendario.html --tema claro --saida robo-claro.svg
"""

import argparse
import re
import urllib.request
from pathlib import Path

PASSO = 16  # distância entre centros de quadrados (12 de quadrado + 4 de vão, como o gráfico do GitHub)
LADO = 12
VEL = 0.11  # segundos por quadrado andado
GIRO = 0.16  # segundos para girar 90° no lugar
LEITURA = 0.22  # parada sobre o quadrado enquanto o "lê"
FIM = 2.5  # pausa com tudo coletado antes de recomeçar

TEMAS = {
    # níveis 0..4 do gráfico; "robo" = corpo, "roda", "sensor" = LiDAR e pulso
    "escuro": {
        "niveis": ["#161b22", "#0a1752", "#0c24b6", "#3550f0", "#8fa2ff"],
        "robo": "#eae3d1", "roda": "#6b7280", "nucleo": "#0e0f1a", "sensor": "#8fa2ff", "borda": "#0e0f1a",
    },
    "claro": {
        "niveis": ["#ebedf0", "#c7cff7", "#8fa2ff", "#3550f0", "#0c24b6"],
        "robo": "#0c24b6", "roda": "#0e0f1a", "nucleo": "#0e0f1a", "sensor": "#3550f0", "borda": "#ffffff",
    },
}


def ler_calendario(usuario=None, html=None):
    if html:
        texto = Path(html).read_text(encoding="utf-8")
    else:
        url = f"https://github.com/users/{usuario}/contributions"
        req = urllib.request.Request(url, headers={"User-Agent": "robo-contribuicoes"})
        with urllib.request.urlopen(req, timeout=30) as r:
            texto = r.read().decode("utf-8")
    dias = {}
    for m in re.finditer(r'<td[^>]*ContributionCalendar-day[^>]*>', texto):
        td = m.group(0)
        pos = re.search(r'contribution-day-component-(\d+)-(\d+)', td)
        nivel = re.search(r'data-level="(\d)"', td)
        if pos and nivel:
            linha, coluna = int(pos.group(1)), int(pos.group(2))
            dias[(coluna, linha)] = int(nivel.group(1))
    if not dias:
        raise SystemExit("calendário vazio: o formato da página do GitHub mudou?")
    return dias


def planejar(dias):
    """Rota gulosa: do ponto atual, o dia aceso mais próximo (distância de Manhattan), em L."""
    alvos = {p for p, n in dias.items() if n > 0}
    atual = (-1, 0)  # entra pela esquerda da primeira linha
    ordem = []
    while alvos:
        prox = min(alvos, key=lambda p: (abs(p[0] - atual[0]) + abs(p[1] - atual[1]), p))
        ordem.append(prox)
        alvos.remove(prox)
        atual = prox
    return ordem


def centro(p):
    return (p[0] * PASSO + LADO / 2, p[1] * PASSO + LADO / 2)


def montar_svg(dias, tema):
    c = TEMAS[tema]
    colunas = max(p[0] for p in dias) + 1
    largura, altura = colunas * PASSO, 7 * PASSO
    ordem = planejar(dias)

    # Linha do tempo: lista de (t, x, y, ângulo) e o instante em que cada alvo é coletado.
    t, pos, ang = 0.0, (-1, 0), 0.0
    quadros = [(t, *centro(pos), ang)]
    coleta = {}

    def andar(destino):
        nonlocal t, pos
        dist = abs(destino[0] - pos[0]) + abs(destino[1] - pos[1])
        if dist == 0:
            return
        t += dist * VEL
        pos = destino
        quadros.append((t, *centro(pos), ang))

    def virar(novo):
        nonlocal t, ang
        delta = (novo - ang + 180) % 360 - 180  # gira pelo lado mais curto
        if abs(delta) < 1:
            return
        t += GIRO * abs(delta) / 90
        ang += delta
        quadros.append((t, *centro(pos), ang))

    for alvo in ordem:
        # primeiro na horizontal (corredor da linha atual), depois na vertical
        if alvo[0] != pos[0]:
            virar(0 if alvo[0] > pos[0] else 180)
            andar((alvo[0], pos[1]))
        if alvo[1] != pos[1]:
            virar(90 if alvo[1] > pos[1] else -90)
            andar((pos[0], alvo[1]))
        coleta[alvo] = t
        t += LEITURA
        quadros.append((t, *centro(pos), ang))
    # sai pela direita
    virar(0)
    andar((colunas + 1, pos[1]))
    total = t + FIM
    quadros.append((total, *centro(pos), ang))

    def pct(x):
        return f"{100 * x / total:.3f}%"

    css = [
        f".q{{stroke:{c['borda']};stroke-width:.6;stroke-opacity:.35}}",
        f".robo{{animation:rota {total:.2f}s linear infinite}}",
        ".lidar{animation:gira 1.1s linear infinite}",
        "@keyframes gira{to{transform:rotate(360deg)}}",
    ]
    passos = " ".join(f"{pct(tq)}{{transform:translate({x:.1f}px,{y:.1f}px) rotate({a:.0f}deg)}}" for tq, x, y, a in quadros)
    css.append(f"@keyframes rota{{{passos}}}")

    corpo = []
    for (col, lin), nivel in sorted(dias.items()):
        x, y = col * PASSO, lin * PASSO
        cor = c["niveis"][nivel]
        if nivel and (col, lin) in coleta:
            k = f"c{col}_{lin}"
            tc = coleta[(col, lin)]
            css.append(f".{k}{{animation:{k} {total:.2f}s step-end infinite}}"
                       f"@keyframes {k}{{0%{{fill:{cor}}}{pct(tc)}{{fill:{c['niveis'][0]}}}}}")
            # pulso de leitura: anel que cresce e some no instante da coleta
            p0, p1 = pct(tc), pct(min(total, tc + 0.6))
            css.append(f".p{k}{{animation:p{k} {total:.2f}s linear infinite;opacity:0;transform-origin:{x + LADO / 2}px {y + LADO / 2}px}}"
                       f"@keyframes p{k}{{0%,{p0}{{opacity:0;transform:scale(.4)}}"
                       f"{pct(tc + 0.01)}{{opacity:.9;transform:scale(.5)}}{p1}{{opacity:0;transform:scale(2.2)}}100%{{opacity:0}}}}")
            corpo.append(f'<rect class="q {k}" x="{x}" y="{y}" rx="2" width="{LADO}" height="{LADO}" fill="{cor}"/>')
            corpo.append(f'<circle class="p{k}" cx="{x + LADO / 2}" cy="{y + LADO / 2}" r="7" fill="none" stroke="{c["sensor"]}" stroke-width="1.4"/>')
        else:
            corpo.append(f'<rect class="q" x="{x}" y="{y}" rx="2" width="{LADO}" height="{LADO}" fill="{cor}"/>')

    # Robô desenhado em torno de (0,0), de frente para +x; o grupo .robo leva posição e rumo.
    # Maior que um quadrado (escala 1.35) para ler como robô; o cone à frente é o campo de visão do sensor.
    robo = f"""<g class="robo"><g transform="scale(1.35)">
  <path d="M7 0 L21 -7.5 Q23 0 21 7.5 Z" fill="{c['sensor']}" fill-opacity=".22"/>
  <rect x="-5.2" y="-9" width="10.4" height="3" rx="1.2" fill="{c['roda']}"/>
  <rect x="-5.2" y="6" width="10.4" height="3" rx="1.2" fill="{c['roda']}"/>
  <rect x="-7" y="-6.4" width="14" height="12.8" rx="3.4" fill="{c['robo']}"/>
  <rect x="5" y="-3.2" width="2.6" height="6.4" rx="1.2" fill="{c['sensor']}"/>
  <g class="lidar"><circle r="3.1" fill="{c['nucleo']}"/><path d="M0 0 L3.1 0" stroke="{c['sensor']}" stroke-width="1.3" stroke-linecap="round"/></g>
</g></g>"""

    margem = 16  # o robô (com o cone) passa da grade nas bordas
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{-margem} {-margem} {largura + 2 * margem} {altura + 2 * margem}" '
            f'width="{largura + 2 * margem}" height="{altura + 2 * margem}" role="img" '
            f'aria-label="Um robozinho percorre o gráfico de contribuições e coleta cada dia com contribuição">'
            f'<style>{"".join(css)}</style>{"".join(corpo)}{robo}</svg>')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--usuario")
    ap.add_argument("--html", help="calendário já baixado (testes)")
    ap.add_argument("--tema", choices=TEMAS, default="escuro")
    ap.add_argument("--saida", required=True)
    a = ap.parse_args()
    if not (a.usuario or a.html):
        ap.error("informe --usuario ou --html")
    dias = ler_calendario(a.usuario, a.html)
    svg = montar_svg(dias, a.tema)
    saida = Path(a.saida)
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(svg, encoding="utf-8")
    acesos = sum(1 for n in dias.values() if n)
    print(f"{saida}: {len(dias)} dias, {acesos} com contribuição, {len(svg) // 1024} KB")


if __name__ == "__main__":
    main()
