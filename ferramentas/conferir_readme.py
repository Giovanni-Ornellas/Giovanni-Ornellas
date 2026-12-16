"""Confere as imagens do README: cada endereço responde como imagem e, se for SVG, é XML válido.

O README depende de serviços externos (cabeçalho, digitação, ícones, cartões). SVG inválido some no GitHub sem
aviso — foi o que aconteceu com um "&" cru no texto do cabeçalho —, por isso o XML também é conferido.

Uso: python3 -I ferramentas/conferir_readme.py [--sem-output]
  --sem-output  ignora as imagens da branch "output" (antes da primeira execução da automação do robô)
"""

import re
import sys
import urllib.request
import xml.dom.minidom
from pathlib import Path

README = Path(__file__).resolve().parent.parent / "README.md"


def main():
    sem_output = "--sem-output" in sys.argv
    texto = README.read_text(encoding="utf-8")
    urls = sorted(set(re.findall(r'(?:src|srcset)="(https://[^"]+)"', texto)))
    falhas = 0
    for url in urls:
        if sem_output and "/output/" in url:
            print(f"IGNORADO  {url}")
            continue
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "conferir-readme"})
            with urllib.request.urlopen(req, timeout=40) as r:
                corpo = r.read()
                tipo = r.headers.get("Content-Type", "")
            svg = corpo.lstrip().startswith(b"<svg") or b"<svg" in corpo[:400]
            if not (tipo.startswith("image/") or svg):
                raise ValueError(f"não é imagem ({tipo})")
            if svg:
                xml.dom.minidom.parseString(corpo)
            print(f"OK        {url[:110]}")
        except Exception as e:  # noqa: BLE001 — relatório: qualquer falha conta
            falhas += 1
            print(f"FALHOU    {url[:110]}\n          {e}")
    # imagens guardadas no próprio repositório (caminho relativo ao README)
    locais = sorted(set(re.findall(r'(?:src|srcset)="(?!https?://)([^"]+)"', texto)))
    for caminho in locais:
        if (README.parent / caminho).is_file():
            print(f"OK        {caminho}")
        else:
            falhas += 1
            print(f"FALHOU    {caminho}\n          arquivo não existe no repositório")
    print(f"{len(urls) + len(locais)} imagens, {falhas} falha(s)")
    sys.exit(1 if falhas else 0)


if __name__ == "__main__":
    main()
