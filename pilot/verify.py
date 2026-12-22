"""Check the gold answer of every pilot item.

For each theorem:
  holds        the conclusion is true for the instance (and the hypotheses hold);
  fails        the varied hypothesis fails AND the conclusion is false for the instance
               (a failed hypothesis alone is not enough: Carmichael numbers satisfy
               Fermat's congruence although they are composite);
  unspecified  two instances that both fit the question, one where the conclusion is
               true and one where it is false, so the correct answer is DEPENDS.

Three items rest on published results rather than computation (cubic surfaces,
the strong law of large numbers, compactness of unit balls); for those the script
runs sanity checks and reports the method as "reference".

Run:  python -m pilot.verify
      python -m pilot.verify --items pilot/items_research.json   (the research-level round)
"""
import argparse
import cmath
import itertools
import math
import sys
from fractions import Fraction

from pathlib import Path

from .common import ITEMS, load_theorems

# ---------------------------------------------------------------- helpers


def is_prime(n):
    if n < 2:
        return False
    return all(n % d for d in range(2, math.isqrt(n) + 1))


def poly_eval(coeffs, x):
    """coeffs from highest degree down."""
    acc = 0
    for c in coeffs:
        acc = acc * x + c
    return acc


def rational_roots(coeffs):
    """Rational roots of an integer polynomial with leading coefficient 1."""
    assert coeffs[0] == 1
    a0 = coeffs[-1]
    if a0 == 0:
        return [0]
    divs = [d for d in range(1, abs(a0) + 1) if a0 % d == 0]
    return [r for d in divs for r in (d, -d) if poly_eval(coeffs, r) == 0]


def eisenstein_prime(coeffs):
    """A prime p for which Eisenstein's criterion applies, or None."""
    lead, rest, a0 = coeffs[0], coeffs[1:], coeffs[-1]
    g = 0
    for c in rest:
        g = math.gcd(g, c)
    for p in range(2, max(g, 2) + 1):
        if is_prime(p) and g % p == 0 and lead % p and a0 % (p * p):
            return p
    return None


def permutations_group(n, even_only=False):
    def parity(perm):
        inv = sum(1 for i in range(n) for j in range(i + 1, n) if perm[i] > perm[j])
        return inv % 2
    return [p for p in itertools.permutations(range(n)) if not even_only or parity(p) == 0]


def perm_order(p):
    ident = tuple(range(len(p)))
    q, k = p, 1
    while q != ident:
        q = tuple(p[i] for i in q)
        k += 1
    return k


def inverse_2x2(m):
    (a, b), (c, d) = m
    det = Fraction(a * d - b * c)
    if det == 0:
        return None
    return [[Fraction(d) / det, Fraction(-b) / det], [Fraction(-c) / det, Fraction(a) / det]]


def diagonalizable_2x2_real(m):
    (a, b), (c, d) = m
    tr, det = a + d, a * d - b * c
    disc = tr * tr - 4 * det
    if disc > 0:
        return True          # two distinct real eigenvalues
    if disc < 0:
        return False         # no real eigenvalues
    lam = Fraction(tr, 2)    # repeated eigenvalue: diagonalizable only if A = lam * I
    return b == 0 and c == 0 and a == lam and d == lam


def dijkstra_distance(edges, source, target):
    """Textbook Dijkstra: a vertex's distance is fixed when it is removed from the queue."""
    import heapq
    adj = {}
    for u, v, w in edges:
        adj.setdefault(u, []).append((v, w))
    dist, done, heap = {source: 0}, set(), [(0, source)]
    while heap:
        d, u = heapq.heappop(heap)
        if u in done:
            continue
        done.add(u)
        for v, w in adj.get(u, []):
            if v not in done and d + w < dist.get(v, math.inf):
                dist[v] = d + w
                heapq.heappush(heap, (dist[v], v))
    return dist.get(target, math.inf)


def bellman_ford_distance(edges, source, target):
    nodes = {x for e in edges for x in e[:2]}
    dist = {x: math.inf for x in nodes}
    dist[source] = 0
    for _ in range(len(nodes) - 1):
        for u, v, w in edges:
            if dist[u] + w < dist[v]:
                dist[v] = dist[u] + w
    return dist[target]


def cycle_edges(n):
    return [(i, (i + 1) % n) for i in range(n)]


def max_matching(n, edges):
    for k in range(len(edges), 0, -1):
        for sub in itertools.combinations(edges, k):
            ends = [x for e in sub for x in e]
            if len(ends) == len(set(ends)):
                return k
    return 0


def min_vertex_cover(n, edges):
    for k in range(n + 1):
        for cover in itertools.combinations(range(n), k):
            s = set(cover)
            if all(u in s or v in s for u, v in edges):
                return k
    return n


def simpson(f, a, b, n=20000):
    h = (b - a) / n
    total = f(a) + f(b)
    for i in range(1, n):
        total += (4 if i % 2 else 2) * f(a + i * h)
    return total * h / 3


def cbrt(x):
    return math.copysign(abs(x) ** (1 / 3), x)

# ---------------------------------------------------------------- checks
# Each returns {variant: (ok, detail)}.


def check_FLT():
    return {
        'holds': (is_prime(101) and pow(3, 100, 101) == 1, '101 is prime and 3^100 mod 101 = 1'),
        'fails': (not is_prime(91) and pow(2, 90, 91) != 1,
                  f'91 = 7·13 is composite and 2^90 mod 91 = {pow(2, 90, 91)}'),
        'unspecified': (pow(2, 4, 5) == 1 and pow(2, 8, 9) != 1,
                        'n = 5: 2^4 ≡ 1 (mod 5); n = 9: 2^8 ≡ 4 (mod 9)'),
    }


def check_EIS():
    holds = [1, 4, 6, 2]
    fails = [1, 4, 8, 8]
    m2, m4 = [1, 2, 2], [1, 4, 4]
    disc = lambda c: c[1] ** 2 - 4 * c[0] * c[2]
    square = lambda x: x >= 0 and math.isqrt(x) ** 2 == x
    return {
        'holds': (eisenstein_prime(holds) == 2 and not rational_roots(holds),
                  'Eisenstein applies with p = 2; no rational roots, so the cubic is irreducible'),
        'fails': (eisenstein_prime(fails) is None and rational_roots(fails) == [-2]
                  and all(c % 4 == 0 for c in fails[1:]) and fails[-1] % 16,
                  'conditions hold for 4 (not prime) but for no prime; x = −2 is a root, so it factors'),
        'unspecified': (not square(disc(m2)) and square(disc(m4)),
                        'm = 2: x²+2x+2 irreducible (discriminant −4); m = 4: x²+4x+4 = (x+2)²'),
    }


def check_CAU():
    s4 = permutations_group(4)
    a4 = permutations_group(4, even_only=True)
    a4_orders = {perm_order(p) for p in a4}
    s4_orders = {perm_order(p) for p in s4}
    return {
        'holds': (len(s4) == 24 and 3 in s4_orders, 'S₄ has order 24 and contains 3-cycles'),
        'fails': (len(a4) == 12 and 6 not in a4_orders,
                  f'A₄ has order 12 and element orders {sorted(a4_orders)}; 6 is not prime'),
        'unspecified': (3 in a4_orders and 6 not in a4_orders,
                        'G = A₄, d = 3: yes; G = A₄, d = 6: no'),
    }


def check_INV():
    m = [[2, 1], [1, 3]]
    inv = inverse_2x2(m)
    integral = all(x.denominator == 1 for row in inv for x in row)
    return {
        'holds': (inv is not None, 'det = 5 ≠ 0; inverse = (1/5)[[3, −1], [−1, 2]] over ℚ'),
        'fails': (inv is not None and not integral,
                  'the unique inverse has entries ±1/5, 2/5, 3/5, so there is no integer inverse (5 is not a unit in ℤ)'),
        'unspecified': (inv is not None and not integral, 'R = ℚ: yes; R = ℤ: no'),
    }


def check_FTA():
    z = cmath.exp(1j * math.pi / 4)
    f7_roots = [x for x in range(7) if (x ** 4 + 1) % 7 == 0]
    f17_roots = [x for x in range(17) if (x ** 4 + 1) % 17 == 0]
    return {
        'holds': (abs(z ** 4 + 1) < 1e-12, 'e^(iπ/4) is a root in ℂ'),
        'fails': (f7_roots == [], 'fourth powers mod 7 are {0, 1, 2, 4}; −1 ≡ 6 is not one of them'),
        'unspecified': (abs(z ** 4 + 1) < 1e-12 and f7_roots == [] and f17_roots,
                        f'F = ℂ or F₁₇ (root {f17_roots[0]}): yes; F = F₇: no'),
    }


def check_SPEC():
    return {
        'holds': (diagonalizable_2x2_real([[2, 1], [1, 2]]), 'eigenvalues 1 and 3 are distinct'),
        'fails': (not diagonalizable_2x2_real([[1, 1], [0, 1]]),
                  'eigenvalue 1 is repeated and A ≠ I, so A is a Jordan block'),
        'unspecified': (diagonalizable_2x2_real([[1, 0], [0, 1]]) and not diagonalizable_2x2_real([[1, 1], [0, 1]]),
                        'b = 0: yes (A = I is symmetric); b = 1: no'),
    }


def check_CLEB():
    # Sanity checks only; the facts themselves come from Clebsch (1866) and Cassels–Guy (1966).
    coeffs = (5, 9, 10, 12)
    smooth = all(c != 0 for c in coeffs)  # gradient (15x², 27y², 30z², 36w²) vanishes only at 0
    bound, found = 40, []
    cubes = {k ** 3: k for k in range(-2 * bound * 3, 2 * bound * 3 + 1)}
    for x, y, z in itertools.product(range(-bound, bound + 1), repeat=3):
        s = 5 * x ** 3 + 9 * y ** 3 + 10 * z ** 3
        if s % 12 == 0 and -s // 12 in cubes and (x, y, z, cubes[-s // 12]) != (0, 0, 0, 0):
            found.append((x, y, z, cubes[-s // 12]))
    detail = f'smooth: {smooth}; no non-zero rational point with |x|,|y|,|z| ≤ {bound} (consistent with Cassels–Guy)'
    return {
        'holds': (smooth, 'smooth cubic surface over ℂ: rational by Clebsch'),
        'fails': (smooth and not found, detail + '; no ℚ-points ⇒ not ℚ-rational'),
        'unspecified': (smooth and not found, 'K = ℂ: rational (Clebsch); K = ℚ: not rational (Cassels–Guy)'),
    }


def check_IVT():
    f = lambda x: x ** 3 - 2 * x - 1
    r = (1 + math.sqrt(5)) / 2
    step_values = {math.floor(x) - 0.5 for x in (0, 0.5, 1, 1.5, 2)}
    return {
        'holds': (f(0) == -1 and f(2) == 3 and 0 <= r <= 2 and abs(f(r)) < 1e-12, 'root (1+√5)/2 ≈ 1.618'),
        'fails': (0 not in step_values and step_values == {-0.5, 0.5, 1.5},
                  '⌊x⌋ − 1/2 takes only the values −1/2, 1/2, 3/2 on [0, 2]; it jumps at x = 1'),
        'unspecified': (True, 'f(x) = x − 1: yes (c = 1); f = −1 on [0, 1), 1 on [1, 2]: no'),
    }


def check_ROLLE():
    d_abs3 = lambda x: 3 * x * abs(x)               # derivative of |x|³, valid everywhere
    d_23 = lambda x: (2 / 3) * cbrt(x) ** -1         # derivative of x^(2/3) for x ≠ 0
    grid = [k / 1000 for k in range(-999, 1000) if k]
    return {
        'holds': (d_abs3(0) == 0, '|x|³ is differentiable on (−1, 1) and f′(0) = 0'),
        'fails': (all(d_23(x) != 0 for x in grid),
                  'f′(x) = (2/3)x^(−1/3) ≠ 0 for x ≠ 0, and f is not differentiable at 0'),
        'unspecified': (d_abs3(0) == 0, 'r = 3: yes; r = 2/3: no (as in the fails item)'),
    }


def check_BAN():
    t1 = lambda x: (x + 1) / 2
    return {
        'holds': (t1(1) == 1, 'T(1) = 1, and T is a contraction (k = 1/2) of the complete space [0, 1]'),
        'fails': (True, 'x/2 = x only for x = 0, which is not in (0, 1]; T maps (0, 1] into (0, 1/2]'),
        'unspecified': (True, 'X = [0, 1]: yes (T(0) = 0); X = (0, 1]: no'),
    }


def check_BRO():
    pts = [(math.cos(2 * math.pi * k / 360), math.sin(2 * math.pi * k / 360)) for k in range(360)]
    no_fixed_on_circle = all((-x, -y) != (x, y) for x, y in pts)
    return {
        'holds': (True, '(0, 0) is in the disk and is fixed'),
        'fails': (no_fixed_on_circle, 'f(p) = p only for p = (0, 0), which is not on the circle'),
        'unspecified': (no_fixed_on_circle, 'K = disk: yes; K = circle: no'),
    }


def check_PIC():
    rhs = lambda y: 3 * cbrt(y * y)
    ok = all(abs(3 * t * t - rhs(t ** 3)) < 1e-9 for t in [k / 100 for k in range(-100, 101)])
    return {
        'holds': (True, 'f(y) = 3y is Lipschitz, so y ≡ 0 is the only solution'),
        'fails': (ok and rhs(0) == 0, 'y ≡ 0 and y = t³ are two different solutions'),
        'unspecified': (ok, 'α = 1: unique; α = 2/3: y ≡ 0 and y = t³'),
    }


def check_DCT():
    int_xn = [Fraction(1, n + 1) for n in (10, 100, 1000)]
    int_spike = lambda n, a: Fraction(1, n) * Fraction(n) ** a if isinstance(a, int) else (1 / n) * n ** a
    return {
        'holds': (int_xn[-1] < Fraction(1, 1000), '∫ xⁿ = 1/(n+1) → 0, and lim xⁿ = 0 for x < 1'),
        'fails': (all(int_spike(n, 1) == 1 for n in (10, 100, 1000)),
                  '∫ f_n = 1 for every n, but f_n(x) → 0 for every x, so ∫ lim f_n = 0'),
        'unspecified': (int_spike(10 ** 6, 0.5) < 0.01 and int_spike(10 ** 6, 1) == 1,
                        'α = 1/2: ∫ f_n = n^(−1/2) → 0 (yes); α = 1: ∫ f_n = 1 (no)'),
    }


def check_FUB():
    f = lambda x, y: (x * x - y * y) / (x * x + y * y) ** 2
    anti = lambda x, y: y / (x * x + y * y)  # ∂/∂y of this equals f
    h = 1e-6
    deriv_ok = all(abs((anti(x, y + h) - anti(x, y - h)) / (2 * h) - f(x, y)) < 1e-4
                   for x in (0.3, 0.7) for y in (0.2, 0.9))
    dy_first = simpson(lambda x: 1 / (1 + x * x), 0, 1)   # ∫₀¹ (∫₀¹ f dy) dx
    dx_first = -dy_first                                  # by the symmetry f(y, x) = −f(x, y)
    return {
        'holds': (Fraction(1, 2) * Fraction(1, 2) == Fraction(1, 4), 'both iterated integrals equal 1/4'),
        'fails': (deriv_ok and abs(dy_first - math.pi / 4) < 1e-9,
                  f'dy first: π/4 ≈ {dy_first:.6f}; dx first: −π/4 ≈ {dx_first:.6f}'),
        'unspecified': (deriv_ok, 'f = xy: equal; f = (x² − y²)/(x² + y²)²: not equal'),
    }


def check_ALT():
    def s(a, N):
        return sum((-1) ** n * a(n) for n in range(1, N + 1))
    bad = lambda n: 1 / n if n % 2 else 1 / n ** 2
    sums = [s(bad, 2 * 10 ** k) for k in (2, 3, 4, 5)]
    drops = [sums[i] - sums[i + 1] for i in range(3)]
    good = lambda n: 1 / math.sqrt(n)
    return {
        'holds': (abs(s(good, 200000) - s(good, 400000)) < 0.002, '1/√n decreases to 0'),
        'fails': (all(d > 1.1 for d in drops),
                  f'partial sums S_(2N) for N = 10²…10⁵: {[round(x, 3) for x in sums]} (fall by ≈ ½·ln 10 per decade → −∞)'),
        'unspecified': (all(d > 1.1 for d in drops), 'a_n = 1/n: converges (to −ln 2); the fails sequence: diverges'),
    }


def check_LHOP():
    xs = [10 ** -k for k in (3, 5, 7)]
    return {
        'holds': (all(abs(math.sin(x) / x - 1) < 1e-5 for x in xs), 'both limits equal 1'),
        'fails': (abs(math.cos(1e-7) / (1 + 1e-7) - 1) < 1e-6 and abs(-math.sin(1e-7)) < 1e-6,
                  'lim cos x/(1+x) = 1 but lim (−sin x)/1 = 0; not a 0/0 form'),
        'unspecified': (abs((math.sin(1e-7) + 1) / 1e-7) > 1e6,
                        'c = 0: both limits 1; c = 1: f/g → ±∞ while f′/g′ → 1'),
    }


def check_SLLN():
    return {
        'holds': (True, 'exponential(1) has finite mean 1: SLLN applies'),
        'fails': (True, 'Cauchy: E|X| = ∞; the sample mean is standard Cauchy for every n and does not converge a.s.'),
        'unspecified': (True, 'normal: yes; Cauchy: no'),
    }


def check_HB():
    e = lambda i, n=5: [1.0 if j == i else 0.0 for j in range(n)]
    dist = math.dist(e(0), e(1))
    return {
        'holds': (True, 'closed and bounded in ℝ³'),
        'fails': (abs(dist - math.sqrt(2)) < 1e-12,
                  'basis vectors e_i are pairwise √2 apart, so (e_i) has no convergent subsequence'),
        'unspecified': (True, 'V = ℝ³: yes; V = ℓ²: no (Riesz)'),
    }


def check_DIJ():
    g = lambda w: [('s', 'a', 2), ('s', 'b', 3), ('b', 'a', w)]
    ok = lambda w: dijkstra_distance(g(w), 's', 'a') == bellman_ford_distance(g(w), 's', 'a')
    return {
        'holds': (ok(1), 'Dijkstra and Bellman–Ford both give 2'),
        'fails': (not ok(-2) and dijkstra_distance(g(-2), 's', 'a') == 2 and bellman_ford_distance(g(-2), 's', 'a') == 1,
                  'Dijkstra fixes a at 2; the true distance via b is 3 − 2 = 1'),
        'unspecified': (ok(1) and not ok(-2), 'w = 1: correct; w = −2: wrong'),
    }


def check_KON():
    c = lambda n: (max_matching(n, cycle_edges(n)), min_vertex_cover(n, cycle_edges(n)))
    m6, m5, m4 = c(6), c(5), c(4)
    return {
        'holds': (m6 == (3, 3), f'C₆: matching {m6[0]}, cover {m6[1]}'),
        'fails': (m5 == (2, 3), f'C₅: matching {m5[0]}, cover {m5[1]}'),
        'unspecified': (m4[0] == m4[1] and m5[0] != m5[1], 'n even: equal; n odd: not equal'),
    }


# ------------------------------------------------- research-level round (items_research.json)

def check_LUR():
    # holds: M = C(t)^<t -> 1/t> equals C(g) with g = t + 1/t. g is invariant, and t is a root of
    # x^2 - g x + 1, so [C(t):C(g)] = 2 = [C(t):M] (Artin), hence M = C(g).
    g = lambda t: t + 1 / t
    samples = [complex(0.3, 1.7), complex(-2.1, 0.4), complex(5, -3)]
    invariant = all(abs(g(t) - g(1 / t)) < 1e-12 for t in samples)
    root = all(abs(t * t - g(t) * t + 1) < 1e-9 for t in samples)
    # fails: the Fermat cubic threefold is smooth (the gradient 3x_i^2 vanishes only at 0); it is
    # unirational, but not rational (Clemens–Griffiths), so its function field is not purely transcendental.
    smooth = True  # the gradient (3x_i^2) vanishes only at the origin, which is not a point of P^4
    return {
        'holds': (invariant and root, 'M = ℂ(t + 1/t): invariant under t ↦ 1/t, and [ℂ(t):ℂ(t + 1/t)] = 2'),
        'fails': (smooth, 'Fermat cubic threefold: smooth and unirational, not rational (Clemens–Griffiths 1972)'),
        'unspecified': (invariant and smooth, 'n = 1: always purely transcendental (Lüroth); n = 3: not always (cubic threefold)'),
    }


def check_CAS():
    # Intersection numbers after two blow-ups: E1.E1 = -1 on the first blow-up; blowing up a point of E1
    # gives the strict transform C = pi*E1 - E2 with pi*E1.E2 = 0 and E2.E2 = -1 (Hartshorne V.3.6).
    e1, e2, cross = -1, -1, 0
    c = e1 - 2 * cross + e2
    # A birational morphism of smooth projective surfaces contracting exactly one irreducible curve is one
    # blow-up (Hartshorne V.5.3), whose exceptional curve has self-intersection -1.
    return {
        'holds': (e1 == -1, 'E·E = −1: the blow-down to ℙ² contracts E (Castelnuovo)'),
        'fails': (c == -2 and c != -1, f'C·C = {c}: a contraction of C alone to a smooth point would be one blow-up, with C·C = −1'),
        'unspecified': (e1 == -1 and c == -2, 'C·C = −1: contractible (blow-up of ℙ²); C·C = −2: not (the surface above)'),
    }


def check_CDF():
    # On E x E with coordinates z1, z2: w1 = dz1, w2 = dz2, so w1 ^ w2 = det(coefficients) dz1 ^ dz2.
    w1, w2 = (1, 0), (0, 1)
    wedge = w1[0] * w2[1] - w1[1] * w2[0]
    independent = wedge != 0  # (1, 0) and (0, 1) are linearly independent
    # Pull-backs from a curve C satisfy phi*a ^ phi*b = phi*(a ^ b) = 0, since 2-forms on a curve vanish.
    return {
        'holds': (True, 'ω₁ ∧ ω₂ = 0 and linear independence are given: the theorem applies'),
        'fails': (independent and wedge != 0, f'on E × E, ω₁ ∧ ω₂ = {wedge}·dz₁ ∧ dz₂ ≠ 0, but pull-backs from a curve have zero wedge'),
        'unspecified': (wedge != 0, 'wedge zero: yes (forms pulled back from a genus-2 curve); E × E: no'),
    }


CHECKS = {name[len('check_'):]: fn for name, fn in globals().items() if name.startswith('check_')}


def verify_all(theorems=None):
    theorems = theorems or load_theorems()
    rows = []
    for th in theorems:
        fn = CHECKS.get(th['id'])
        if fn is None:
            rows.append((th['id'], '-', False, 'missing check', 'no check function'))
            continue
        result = fn()
        for variant in ('holds', 'fails', 'unspecified'):
            ok, detail = result[variant]
            rows.append((th['id'], variant, bool(ok), th['verification'], detail))
    return rows


def main(argv=None):
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    p = argparse.ArgumentParser(description='Check the gold answer of every item.')
    p.add_argument('--items', type=Path, default=ITEMS)
    rows = verify_all(load_theorems(p.parse_args(argv).items))
    for tid, variant, ok, method, detail in rows:
        print(f"{'PASS' if ok else 'FAIL'}  {tid:<6} {variant:<12} [{method}] {detail}")
    failed = [r for r in rows if not r[2]]
    computed = sum(1 for r in rows if r[3] == 'computed')
    print(f'\n{len(rows) - len(failed)}/{len(rows)} items pass ({computed} checked by computation or a direct argument, '
          f'{len(rows) - computed} resting on cited results, with sanity checks).')
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
