"""Quick test of all API endpoints."""
import urllib.request
import json

BASE = "http://localhost:8000"

def get(path):
    r = urllib.request.urlopen(f"{BASE}{path}")
    return json.loads(r.read())

# Test 1: Ratings
print("=" * 50)
print("TEST: /api/equipos/ratings")
d = get("/api/equipos/ratings")
print(f"  Teams: {len(d['equipos'])}")
for e in d["equipos"][:5]:
    print(f"    {e['equipo']}: ATK={e['ataque']}, DEF={e['defensa']}, PJ={e['pj']}")

# Test 2: Picks Hoy
print("\n" + "=" * 50)
print("TEST: /api/picks/hoy")
d = get("/api/picks/hoy")
print(f"  Fecha: {d['fecha']}")
print(f"  Partidos: {len(d['partidos'])}")
print(f"  Bank: {d['bank']}")
for p in d["partidos"][:3]:
    pick = p["pick_1x2"]
    print(f"    {p['local']} vs {p['visita']}: {pick['pick']} (EV={pick['ev']}, Señal={pick['senal']})")
    print(f"      λ_home={p['lambda_home']}, λ_away={p['lambda_away']}, Marcador={p['marcador_probable']['score']}")

# Test 3: Picks 1X2
print("\n" + "=" * 50)
print("TEST: /api/picks/1x2")
d = get("/api/picks/1x2")
print(f"  Total picks: {len(d['picks'])}")
for p in d["picks"][:3]:
    print(f"    {p['local']} vs {p['visita']}: {p['pick']} (EV={p['ev']}, Señal={p['senal']})")

# Test 4: Picks Totals
print("\n" + "=" * 50)
print("TEST: /api/picks/totals")
d = get("/api/picks/totals")
print(f"  Total picks: {len(d['picks'])}")
for p in d["picks"][:3]:
    print(f"    {p['local']} vs {p['visita']}: L{p['linea']} {p['lado']} (EV={p['ev']}, Señal={p['senal']})")

# Test 5: Bank
print("\n" + "=" * 50)
print("TEST: /api/bank")
d = get("/api/bank")
print(f"  Balance: ${d['balance']:,.2f} MXN")
print(f"  History entries: {len(d['history'])}")

# Test 6: History
print("\n" + "=" * 50)
print("TEST: /api/picks/history")
d = get("/api/picks/history")
print(f"  Historical 1X2: {len(d['picks_1x2'])}")
print(f"  Historical totals: {len(d['picks_totals'])}")

print("\n" + "=" * 50)
print("ALL API TESTS PASSED ✓")
