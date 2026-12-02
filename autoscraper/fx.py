"""Valuutakursid EKP-st (1 ühik valuutat = X eurot). Kui EKP ei vasta, kasutame settings.yaml varukursse."""
from __future__ import annotations

import logging
import xml.etree.ElementTree as ET

import requests

ECB_URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
log = logging.getLogger(__name__)


def rates_to_eur(fallback: dict[str, float]) -> dict[str, float]:
    rates = {k: float(v) for k, v in fallback.items()}
    try:
        xml = requests.get(ECB_URL, timeout=20).text
        for el in ET.fromstring(xml).iter():
            if el.get("currency") and el.get("rate"):
                rates[el.get("currency")] = 1.0 / float(el.get("rate"))
        rates["EUR"] = 1.0
    except Exception as e:  # noqa: BLE001
        log.warning("EKP kursid ei tulnud (%s), kasutan varukursse", e)
    return rates
