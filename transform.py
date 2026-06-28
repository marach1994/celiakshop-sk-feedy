#!/usr/bin/env python3
"""Transform Google Merchant feed z celiakshop.sk — náhrada za Mergado projekt."""

import os
import re
import sys
import xml.etree.ElementTree as ET
import yaml
import requests

G_NS = "http://base.google.com/ns/1.0"
ET.register_namespace("g", G_NS)
ET.register_namespace("", "")


def g(tag):
    return f"{{{G_NS}}}{tag}"


def get_el(item, tag):
    el = item.find(tag)
    return el


def get_text(item, tag):
    el = item.find(tag)
    return (el.text or "").strip() if el is not None else ""


def set_or_create(item, tag, value):
    el = item.find(tag)
    if el is None:
        el = ET.SubElement(item, tag)
    el.text = value


def copy_if_missing(item, src_tag, dst_tag):
    """Zkopíruje hodnotu src do dst pokud dst chybí."""
    if item.find(dst_tag) is None:
        src = get_text(item, src_tag)
        if src:
            set_or_create(item, dst_tag, src)


def fix_availability(value):
    return value.replace(" ", "_")


def main():
    with open("rules.yaml", encoding="utf-8") as f:
        rules = yaml.safe_load(f)

    feed_url = rules["feed_url"]
    print(f"Stahování feedu: {feed_url}")

    try:
        resp = requests.get(feed_url, timeout=120)
        resp.raise_for_status()
    except requests.RequestException as e:
        sys.exit(f"Chyba stahování feedu: {e}")

    print(f"Staženo: {len(resp.content) / 1024:.0f} KB")

    raw = resp.content
    ns_matches = re.findall(rb'xmlns:(\w+)="([^"]+)"', raw[:2000])
    for prefix, uri in ns_matches:
        ET.register_namespace(prefix.decode(), uri.decode())

    try:
        root = ET.fromstring(raw)
    except ET.ParseError as e:
        sys.exit(f"Chyba parsování XML: {e}")

    channel = root.find("channel")
    if channel is None:
        sys.exit("XML neobsahuje element <channel>")

    items = channel.findall("item")
    print(f"Nalezeno produktů: {len(items)}")

    for item in items:
        # ── Formátová konverze: RSS → Google namespace ───────────────────────
        copy_if_missing(item, "title",       g("title"))
        copy_if_missing(item, "link",        g("link"))
        copy_if_missing(item, "description", g("description"))

        # ── Oprava availability: "in stock" → "in_stock" ─────────────────────
        avail_el = item.find(g("availability"))
        if avail_el is not None and avail_el.text:
            avail_el.text = fix_availability(avail_el.text.strip())

        # ── max_handling_time default 0 ───────────────────────────────────────
        if item.find(g("max_handling_time")) is None:
            set_or_create(item, g("max_handling_time"), "0")

        # ── Pravidlo: custom_label_1 = brand ─────────────────────────────────
        brand = get_text(item, g("brand"))
        if brand:
            set_or_create(item, g("custom_label_1"), brand)

    os.makedirs("output", exist_ok=True)
    out_path = "output/google-merchant-sk.xml"

    tree = ET.ElementTree(root)
    ET.indent(tree, space="  ")
    tree.write(out_path, xml_declaration=True, encoding="unicode")

    size_kb = os.path.getsize(out_path) / 1024
    print(f"Zapsáno: {out_path} ({size_kb:.0f} KB)")


if __name__ == "__main__":
    main()
