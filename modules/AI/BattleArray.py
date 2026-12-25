from pathlib import Path

battleArraies = Path(__file__).with_name('formations.txt').read_text(encoding='ascii').splitlines()
