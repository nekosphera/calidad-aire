"""Exploración temporal (se borrará)."""
import io, requests
from pypdf import PdfReader
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131 Safari/537.36"}
for u in ("https://www.juntadeandalucia.es/medioambiente/atmosfera/informes_siva/meses26/IMA2604.pdf",
          "https://www.juntadeandalucia.es/medioambiente/atmosfera/informes_siva/meses25/IMA2509.pdf"):
    r = requests.get(u, headers=UA, timeout=300)
    print("###", u, r.status_code, len(r.content), r.headers.get("content-type"))
    if r.ok and r.content[:4] == b"%PDF":
        pdf = PdfReader(io.BytesIO(r.content))
        t = "\n".join(f"=== PAG {i}\n" + (p.extract_text(extraction_mode="layout") or "") for i, p in enumerate(pdf.pages[:25]))
        print(t[:60000])
        break
