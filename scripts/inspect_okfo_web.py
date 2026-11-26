import urllib.request
import re

url = 'https://kereso.okfo.gov.hu/'
req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'})
try:
    with urllib.request.urlopen(req, timeout=15) as resp:
        html = resp.read().decode('utf-8', errors='ignore')
        print(f"Status: {resp.status}, HTML length: {len(html)}")
        
        # Check title
        title_m = re.search(r'<title>(.*?)</title>', html, re.IGNORECASE)
        print("Page Title:", title_m.group(1) if title_m else "No title")
        
        # Check forms
        forms = re.findall(r'<form[^>]*>', html, re.IGNORECASE)
        print(f"Found {len(forms)} forms:")
        for f in forms:
            print(" ", f)
            
        # Check inputs
        inputs = re.findall(r'<input[^>]*>', html, re.IGNORECASE)
        print(f"Found {len(inputs)} inputs:")
        for inp in inputs[:10]:
            print(" ", inp)
            
        # Check scripts/APIs
        scripts = re.findall(r'<script[^>]*src=[\"\']([^\"\']+)[\"\']', html, re.IGNORECASE)
        print(f"Found {len(scripts)} script tags:")
        for s in scripts:
            print(" ", s)
except Exception as e:
    print("Error connecting to OKFŐ:", e)
