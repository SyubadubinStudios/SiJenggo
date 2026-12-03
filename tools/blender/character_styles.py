"""
Per-character & per-enemy animation sets for Si Jenggo.

Uses the canonical anatomical pose engine in sijenggo_pipeline.py (auto A-pose compensation,
auto foot grounding, smooth Bezier curves, quaternion-flip cleanup) to give EVERY hero, enemy,
and boss signature stances, walks, specials, taunts, victories, and cinematic boss intros:

  Heroes:
    jenggo (brawler)   idle: heavy hunched street-brawler bob · victory: double-biceps flex · taunt: beckon
    bima   (silat)     idle/walk: low Pencak Silat kuda-kuda · victory: graceful sembah salute bow
    rani   (agent)     idle: tactical hand-to-earpiece stance · gadget: wrist-device aim · victory: hands on hips
    ucup   (sarung)    idle: calm tasbih stance · spin: wide-armed sarong whirl · victory: respectful doa palms-up

  Enemies (distinct street personalities):
    preman_gang        cocky slouched street punk bob
    preman_pisau       low crouched menacing knife-fighter stance
    tukang_pukul       wide hulking bodyguard brawler idle & heavy march
    jagoan_silat       enemy silat kuda-kuda stance & silat step
    pelempar_botol     swaying tipsy street drunkard idle
    ninja_garuda       low crouched shinobi stealth stance & lean-forward ninja run
    robot_garuda       imposing mechanical combat stance & heavy hydraulic mech march

  Bosses (unique cinematic intros + characteristic idle stances):
    bang_kodir         chest-pound & roaring kingpin intro + cocky boss idle
    kapten_badai       sea-captain salute/anchor raise & roar intro
    nyi_angin_laut     graceful mystical levitation & sleeve-sweep intro + floating idle
    raja_penebang      heavy lumberjack axe-shoulder & roar intro
    jagal_merapi       ground-shattering magma slam & roar intro
    patih_abadi        regal Javanese royal bow & heirloom keris draw intro
    jenderal_garuda    folded-arms general reveal -> dramatic wing-frame arms open & roar intro

Run headless from repo root:
    blender --background --factory-startup --python tools/blender/character_styles.py
    blender --background --factory-startup --python tools/blender/character_styles.py -- jenggo bima
"""

import os
import sys
import bpy

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
_TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)

from sijenggo_pipeline import (  # noqa: E402
    CHARACTER_SPECS,
    GUARD,
    RELAXED,
    clear_scene,
    export,
    make_action,
    make_pose,
    over,
)

MODELS = os.path.join(REPO, "assets", "models")

STYLES = {
    # Heroes
    "jenggo": "brawler",
    "bima": "silat",
    "rani": "agent",
    "ucup": "sarung",
    # Enemies
    "preman_gang": "enemy_punk",
    "preman_pisau": "enemy_knife",
    "tukang_pukul": "enemy_brute",
    "jagoan_silat": "enemy_silat",
    "pelempar_botol": "enemy_drunk",
    "ninja_garuda": "enemy_ninja",
    "robot_garuda": "enemy_mech",
    # Bosses
    "bang_kodir": "boss_power",
    "kapten_badai": "boss_tide",
    "nyi_angin_laut": "boss_mystic",
    "raja_penebang": "boss_logger",
    "jagal_merapi": "boss_volcano",
    "patih_abadi": "boss_temple",
    "jenderal_garuda": "boss_wings",
}


def replace_action(arm, name, keys, loop=False, palm_fwd_deg=0.0):
    """Drops an existing clip of that name (action + NLA track) and authors the replacement."""
    old = bpy.data.actions.get(name)
    if arm.animation_data:
        for t in list(arm.animation_data.nla_tracks):
            if t.name == name or any(s.action == old for s in t.strips):
                arm.animation_data.nla_tracks.remove(t)
    if old is not None:
        bpy.data.actions.remove(old)
    return make_action(arm, name, keys, loop=loop, palm_fwd_deg=palm_fwd_deg)


# ───────────────────────────── Heroes ─────────────────────────────

def style_brawler(arm, H, pf):
    """Si Jenggo: heavy hunched street brawler, double-biceps flex victory, cocky beckon taunt."""
    R = lambda name, keys, loop=False: replace_action(arm, name, keys, loop=loop, palm_fwd_deg=pf)  # noqa: E731
    hunch = make_pose(
        hips=(8, 0, -14), spine=(12, 0, -6), chest=(8, 0, 4), neck=(-8, 0, 10), head=(-10, 0, 8),
        shL=(10, 14), uaL=(54, 38, 12), faL=(108, 14), haL=(8, 0),
        shR=(10, 10), uaR=(58, 28, 16), faR=(118, 18), haR=(8, 0),
        thL=(26, 12, 12), knL=34, ftL=8,
        thR=(-18, 12, 18), knR=28, ftR=-8,
    )
    roll = over(
        hunch,
        spine=(14, -4, -2), chest=(10, -3, 10), head=(-12, 3, 6),
        shL=(14, 18), shR=(6, 6),
        uaL=(56, 42, 14), faL=(112, 16),
        uaR=(62, 22, 18), faR=(122, 20),
        thL=(30, 12, 12), knL=40, ftL=10,
        thR=(-20, 12, 18), knR=34, ftR=-12,
    )
    R("idle", [(0.0, hunch), (0.6, roll), (1.2, hunch)], loop=True)

    # Double-biceps flex: arms out & slightly up, externally rotated so curled fists frame head cleanly!
    flex_a = make_pose(
        hips=(-4, 0, 0), spine=(-6, 0, 0), chest=(-8, 0, 0), head=(-8, 0, 0),
        shL=(8, -4), uaL=(-8, 10, 76), faL=(120, 24), haL=(12, 0),
        shR=(8, -4), uaR=(-8, 10, 76), faR=(120, 24), haR=(12, 0),
        thL=(10, 14, 12), knL=14, ftL=4,
        thR=(10, 14, 12), knR=14, ftR=4,
    )
    flex_b = over(flex_a, spine=(-10, 0, 0), chest=(-12, 0, 0), uaL=(-14, 12, 82), faL=(128, 28), uaR=(-14, 12, 82), faR=(128, 28))
    R("victory", [(0.0, GUARD), (0.35, flex_a), (0.85, flex_b), (1.45, flex_a)], loop=True)

    # Taunt: right arm reaches out & curls fingers back twice ("sini lo!")
    beckon_out = over(
        hunch,
        hips=(2, 0, -10), spine=(0, 0, -6), chest=(-4, 0, -6), head=(-6, 0, 16),
        shR=(4, 12), uaR=(14, 62, 42), faR=(28, 65), haR=(-14, 0),
    )
    beckon_in = over(beckon_out, uaR=(20, 58, 52), faR=(86, 82), haR=(26, 0))
    R("taunt", [(0.0, hunch), (0.2, beckon_out), (0.4, beckon_in), (0.6, beckon_out), (0.8, beckon_in), (1.1, hunch)])


def style_silat(arm, H, pf):
    """Bima: low agile Pencak Silat kuda-kuda stance, flowing silat step, graceful sembah salute."""
    R = lambda name, keys, loop=False: replace_action(arm, name, keys, loop=loop, palm_fwd_deg=pf)  # noqa: E731
    stance = make_pose(
        hips=(10, 0, -24), spine=(10, 0, -10), chest=(6, 0, -6), neck=(-4, 0, 22), head=(-6, 0, 18),
        shL=(4, 14), uaL=(30, 52, 18), faL=(52, 32), haL=(-34, 0),   # lead open silat palm forward
        shR=(6, 6),  uaR=(62, 22, 18), faR=(116, 26), haR=(-24, 0),  # rear hand guarding chest/ribs
        thL=(42, 22, 18), knL=54, ftL=12,
        thR=(-16, 20, 22), knR=32, ftR=-6,
    )
    flow = over(
        stance,
        spine=(12, 0, -4), chest=(8, 0, 2),
        uaL=(36, 48, 24), faL=(66, 38), haL=(-38, 0),
        uaR=(56, 30, 22), faR=(108, 30),
        thL=(46, 24, 18), knL=60, ftL=14,
        thR=(-18, 22, 22), knR=38, ftR=-8,
    )
    R("idle", [(0.0, stance), (0.8, flow), (1.6, stance)], loop=True)

    # Low fluid silat glide-step walk
    s_L = over(stance, hips=(12, 0, -10), thL=(46, 16, 12), knL=44, ftL=10, thR=(-24, 16, 20), knR=36, ftR=-12,
               uaL=(34, 48, 16), faL=(58, 28), uaR=(58, 30, 16), faR=(108, 22))
    s_R = over(stance, hips=(12, 0, -26), thL=(-18, 16, 16), knR=44, ftL=-10, thR=(44, 18, 14), knL=36, ftR=10,
               uaL=(42, 44, 18), faL=(70, 32), uaR=(54, 36, 18), faR=(96, 24))
    R("walk", [
        (0.0, s_L, (0, 0, 0), (), "L"),
        (0.20, stance, (0, 0, 0.015 * H), (), "L"),
        (0.40, s_R, (0, 0, 0), (), "R"),
        (0.60, stance, (0, 0, 0.015 * H), (), "R"),
        (0.80, s_L, (0, 0, 0), (), "L"),
    ], loop=True)

    # Sembah salute: elbows gently forward, forearms tucked tightly inward so palms press together at sternum!
    sembah = make_pose(
        hips=(2, 0, 0), spine=(4, 0, 0), chest=(2, 0, 0), head=(4, 0, 0),
        shL=(0, 18), uaL=(56, 56, 20), faL=(138, 36), haL=(-26, 12),
        shR=(0, 18), uaR=(56, 56, 20), faR=(138, 36), haR=(-26, 12),
        thL=(4, 6, 8), knL=8, ftL=4,
        thR=(4, 6, 8), knR=8, ftR=4,
    )
    bow = over(sembah, spine=(16, 0, 0), chest=(12, 0, 0), head=(14, 0, 0))
    R("victory", [(0.0, stance), (0.4, sembah), (1.0, bow), (1.8, sembah)], loop=True)


def style_agent(arm, H, pf):
    """Mbak Rani: crisp tactical stance (hand at earpiece), wrist-gadget aim, confident hands-on-hips victory."""
    R = lambda name, keys, loop=False: replace_action(arm, name, keys, loop=loop, palm_fwd_deg=pf)  # noqa: E731
    ear = make_pose(
        hips=(2, 0, -14), spine=(4, 0, -4), chest=(2, 0, 4), neck=(-2, -4, 10), head=(-2, -6, 12),
        shL=(2, 10), uaL=(58, 34, 12), faL=(96, 14), haL=(-12, 0),
        shR=(10, 12), uaR=(28, 36, 78), faR=(142, 22), haR=(-8, 0),   # right fingertips tucked right at ear/headset!
        thL=(18, 8, 10), knL=22, ftL=4,
        thR=(-14, 10, 18), knR=18, ftR=-4,
    )
    listen = over(ear, head=(-4, -10, 18), spine=(5, 0, -2), uaL=(60, 36, 14), faL=(102, 16))
    R("idle", [(0.0, ear), (0.9, listen), (1.8, ear)], loop=True)

    # Wrist-gadget aim: laser-straight tactical stance aiming right wrist forward (34+14+42=90 deg!), left hand bracing
    aim_wind = over(GUARD, spine=(4, 0, -14), uaR=(46, 34, 18), faR=(96, 16))
    aim = make_pose(
        hips=(6, 0, 12), spine=(6, 0, 10), chest=(4, 0, 12), neck=(-4, 0, -16), head=(-4, 0, -18),
        shR=(6, 14), uaR=(8, 42, 4), faR=(10, 10), haR=(-24, 0),
        shL=(4, 16), uaL=(36, 56, 16), faL=(72, 22), haL=(-12, 0),
        thL=(28, 10, 10), knL=34, ftL=6,
        thR=(-22, 10, 22), knR=22, ftR=-10,
    )
    R("gadget", [(0.0, ear), (0.10, aim_wind), (0.20, aim, (0, -0.05 * H, 0)), (0.38, aim, (0, -0.05 * H, 0)), (0.55, ear)])

    # Victory: confident tactical hands-on-hips (arms angled down-out, elbows bent tightly inward onto belt/waist!)
    hips_a = make_pose(
        hips=(-2, 5, -6), spine=(-2, -5, 4), chest=(-2, -2, 6), head=(-2, 4, -4),
        shL=(0, -4), uaL=(54, -10, -56), faL=(116, -24), haL=(14, 0),
        shR=(0, -4), uaR=(54, -10, -56), faR=(116, -24), haR=(14, 0),
        thL=(4, 10, 8), knL=6, ftL=2,
        thR=(10, 12, 18), knR=16, ftR=6,
    )
    hips_b = over(hips_a, spine=(-3, -3, -2), head=(-4, -3, 6))
    R("victory", [(0.0, ear), (0.35, hips_a), (1.15, hips_b), (2.0, hips_a)], loop=True)


def style_sarung(arm, H, pf):
    """Ustad Ucup: serene tasbih counting idle, wide sarong whirl spin, authentic respectful doa victory."""
    R = lambda name, keys, loop=False: replace_action(arm, name, keys, loop=loop, palm_fwd_deg=pf)  # noqa: E731
    calm = make_pose(
        hips=(2, 0, -6), spine=(4, 0, -2), chest=(2, 0, 2), head=(4, 0, 6),
        shL=(0, 0), uaL=(78, 4, 0), faL=(18, -30), haL=(0, 0),    # left arm relaxed naturally at side
        shR=(2, 10), uaR=(62, 30, 14), faR=(112, 12), haR=(6, 0), # right hand gently counting tasbih near chest
        thL=(8, 8, 8), knL=12, ftL=4,
        thR=(-6, 8, 12), knR=10, ftR=-2,
    )
    count = over(calm, head=(8, 0, 6), faR=(116, 20), haR=(-14, 0), spine=(6, 0, -2))
    R("idle", [(0.0, calm), (0.7, count), (1.4, calm)], loop=True)

    # Sarong whirl spin: arms spread wide, spinning gracefully!
    wide = make_pose(
        hips=(0, 0, 0), spine=(-4, 0, 0), chest=(-6, 0, 0), head=(-6, 0, 0),
        shL=(6, -6), uaL=(14, -4, 12), faL=(18, 20), haL=(-18, 0),
        shR=(6, -6), uaR=(14, -4, 12), faR=(18, 20), haR=(-18, 0),
        thL=(16, 10, 8), knL=24, ftL=8,
        thR=(-10, 10, 12), knR=20, ftR=-6,
    )
    R("spin", [
        (0.0, calm),
        (0.08, wide, (0, 0, 0.03 * H), [("Z", 30)], None),
        (0.20, wide, (0, 0, 0.05 * H), [("Z", 150)], None),
        (0.32, wide, (0, 0, 0.05 * H), [("Z", 270)], None),
        (0.44, wide, (0, 0, 0.02 * H), [("Z", 355)], None),
        (0.58, calm),
    ])

    # Doa victory: elbows naturally at sides, forearms angled cleanly together with palms upturned in prayer!
    doa_a = make_pose(
        hips=(2, 0, 0), spine=(4, 0, 0), chest=(2, 0, 0), head=(10, 0, 0),
        shL=(0, 12), uaL=(60, 42, 12), faL=(104, 34), haL=(-14, 0),
        shR=(0, 12), uaR=(60, 42, 12), faR=(104, 34), haR=(-14, 0),
        thL=(4, 6, 8), knL=8, ftL=4,
        thR=(4, 6, 8), knR=8, ftR=4,
    )
    doa_b = over(doa_a, head=(16, 0, 0), spine=(6, 0, 0), faL=(108, 40), faR=(108, 40))
    R("victory", [(0.0, calm), (0.5, doa_a), (1.5, doa_b), (2.4, doa_a)], loop=True)


# ───────────────────────────── Enemies ─────────────────────────────

def style_enemy(arm, H, kind, pf):
    R = lambda name, keys, loop=False: replace_action(arm, name, keys, loop=loop, palm_fwd_deg=pf)  # noqa: E731
    if kind == "enemy_punk":
        # Preman Gang: cocky slouched street punk bobbing shoulders
        p1 = make_pose(
            hips=(6, 3, -18), spine=(10, -4, -6), chest=(6, -2, 6), head=(-8, 4, 16),
            shL=(6, 12), uaL=(58, 34, 10), faL=(94, 10),
            shR=(2, 6),  uaR=(66, 16, 12), faR=(104, 14),
            thL=(20, 10, 12), knL=24, ftL=4,
            thR=(-18, 12, 20), knR=20, ftR=-6,
        )
        p2 = over(p1, spine=(13, 3, -10), chest=(8, 2, 10), uaL=(54, 40, 12), uaR=(62, 22, 16), knL=34, knR=30)
        R("idle", [(0.0, p1), (0.55, p2), (1.1, p1)], loop=True)

    elif kind == "enemy_knife":
        # Preman Pisau: crouched dangerous knife-fighter stance (right knife hand low & cocked)
        k1 = make_pose(
            hips=(12, 0, -22), spine=(14, 0, -8), chest=(10, 0, -4), neck=(-8, 0, 18), head=(-10, 0, 18),
            shL=(4, 14), uaL=(44, 52, 14), faL=(84, 14),
            shR=(2, -4), uaR=(62, -6, 16), faR=(82, 12), haR=(12, 0),
            thL=(34, 12, 12), knL=44, ftL=10,
            thR=(-22, 14, 22), knR=38, ftR=-12,
        )
        k2 = over(k1, spine=(16, 0, -4), uaL=(48, 56, 16), uaR=(66, -12, 18), knL=52, knR=44)
        R("idle", [(0.0, k1), (0.5, k2), (1.0, k1)], loop=True)

    elif kind == "enemy_brute":
        # Tukang Pukul: wide hulking intimidator stance with heavy swaying arms
        b1 = make_pose(
            hips=(4, 0, -10), spine=(8, 0, -4), chest=(6, 0, 4), head=(-8, 0, 8),
            shL=(10, 8), uaL=(54, 22, 8), faL=(78, 10),
            shR=(10, 8), uaR=(54, 22, 8), faR=(78, 10),
            thL=(18, 16, 16), knL=24, ftL=6,
            thR=(-12, 16, 18), knR=20, ftR=-6,
        )
        b2 = over(b1, spine=(11, -3, -6), chest=(8, -3, 8), shL=(14, 12), shR=(8, 4), knL=30, knR=26)
        R("idle", [(0.0, b1), (0.7, b2), (1.4, b1)], loop=True)

    elif kind == "enemy_silat":
        # Jagoan Silat: aggressive martial arts horse stance
        s1 = make_pose(
            hips=(10, 0, -20), spine=(10, 0, -8), chest=(6, 0, -4), head=(-6, 0, 24),
            shL=(4, 14), uaL=(36, 58, 18), faL=(64, 28), haL=(-28, 0),
            shR=(6, 8),  uaR=(58, 28, 18), faR=(114, 24), haR=(-20, 0),
            thL=(40, 20, 16), knL=54, ftL=14,
            thR=(-14, 20, 22), knR=48, ftR=-10,
        )
        s2 = over(s1, uaL=(42, 52, 22), faL=(74, 34), knL=60, knR=54)
        R("idle", [(0.0, s1), (0.7, s2), (1.4, s1)], loop=True)

    elif kind == "enemy_drunk":
        # Pelempar Botol: loose swaying drunken brawler bob
        d1 = make_pose(
            hips=(4, -6, -12), spine=(8, -8, -4), chest=(6, -6, 6), head=(-6, 10, 12),
            shL=(0, 8), uaL=(62, 26, 12), faL=(82, 16),
            shR=(2, 4), uaR=(56, 30, 14), faR=(92, 20),
            thL=(16, 12, 14), knL=22, ftL=6,
            thR=(-12, 12, 18), knR=18, ftR=-4,
        )
        d2 = over(d1, hips=(6, 7, -8), spine=(10, 8, 4), chest=(4, 6, -4), head=(-8, -10, 8),
                  uaL=(58, 34, 16), uaR=(64, 20, 10), knL=28, knR=24)
        R("idle", [(0.0, d1), (0.75, d2), (1.5, d1)], loop=True)

    elif kind == "enemy_ninja":
        # Ninja Garuda: low predatory crouched stealth idle + lean-forward shinobi sprint walk!
        n1 = make_pose(
            hips=(16, 0, -24), spine=(18, 0, -10), chest=(14, 0, -6), neck=(-14, 0, 20), head=(-16, 0, 20),
            shL=(4, 16), uaL=(38, 56, 16), faL=(88, 22), haL=(-22, 0),
            shR=(4, 4),  uaR=(54, 12, 18), faR=(116, 20), haR=(-16, 0),
            thL=(50, 16, 14), knL=68, ftL=18,
            thR=(-20, 18, 22), knR=58, ftR=-16,
        )
        n2 = over(n1, spine=(21, 0, -8), knL=74, knR=64, uaL=(42, 58, 18))
        R("idle", [(0.0, n1), (0.55, n2), (1.1, n1)], loop=True)

        # Classic low ninja forward sprint (torso leaned forward, arms swept cleanly back!)
        nr_L = make_pose(
            hips=(20, 0, 10), spine=(22, 0, -8), chest=(18, 0, -8), neck=(-18, 0, 6), head=(-18, 0, 6),
            shL=(0, -14), uaL=(54, -44, 6), faL=(24, 0),
            shR=(0, -14), uaR=(54, -44, 6), faR=(24, 0),
            thL=(52, 6, 4), knL=18, ftL=14,
            thR=(-32, 6, 6), knR=56, ftR=-24,
        )
        nr_R = over(nr_L, hips=(20, 0, -10), spine=(22, 0, 8), chest=(18, 0, 8), head=(-18, 0, -6),
                    thL=(-32, 6, 6), knL=56, ftL=-24, thR=(52, 6, 4), knR=18, ftR=14)
        R("walk", [
            (0.0, nr_L, (0, 0, 0), (), "L"),
            (0.24, nr_R, (0, 0, 0), (), "R"),
            (0.48, nr_L, (0, 0, 0), (), "L"),
        ], loop=True)

    elif kind == "enemy_mech":
        # Robot Garuda: imposing armored combat stance + heavy hydraulic march
        m1 = make_pose(
            hips=(2, 0, -10), spine=(4, 0, -4), chest=(4, 0, 4), head=(-4, 0, 10),
            shL=(4, 8), uaL=(54, 24, 10), faL=(86, 12),
            shR=(4, 8), uaR=(54, 24, 10), faR=(86, 12),
            thL=(14, 14, 10), knL=18, ftL=4,
            thR=(-10, 14, 12), knR=16, ftR=-4,
        )
        m2 = over(m1, chest=(6, 0, 4), uaL=(56, 26, 12), uaR=(56, 26, 12), knL=22, knR=20)
        R("idle", [(0.0, m1), (0.8, m2), (1.6, m1)], loop=True)


# ───────────────────────────── Bosses ─────────────────────────────

def style_boss(arm, H, kind, pf):
    R = lambda name, keys, loop=False: replace_action(arm, name, keys, loop=loop, palm_fwd_deg=pf)  # noqa: E731
    g = GUARD
    P = lambda **kw: over(g, **kw)  # noqa: E731

    roar_out = make_pose(
        hips=(-6, 0, 0), spine=(-12, 0, 0), chest=(-14, 0, 0), neck=(-10, 0, 0), head=(-18, 0, 0),
        shL=(10, -14), uaL=(26, -24, 34), faL=(78, 22), haL=(10, 0),
        shR=(10, -14), uaR=(26, -24, 34), faR=(78, 22), haR=(10, 0),
        thL=(18, 18, 16), knL=28, ftL=10,
        thR=(18, 18, 16), knR=28, ftR=10,
    )
    raise_both = make_pose(
        hips=(-6, 0, 0), spine=(-10, 0, 0), chest=(-10, 0, 0), head=(-14, 0, 0),
        shL=(18, 10), uaL=(-60, 40, 26), faL=(42, 18),
        shR=(18, 10), uaR=(-60, 40, 26), faR=(42, 18),
        thL=(14, 14, 12), knL=20, ftL=6, thR=(-10, 14, 14), knR=16, ftR=-6,
    )

    if kind == "boss_power":
        # Bang Kodir: heavy alternating chest-thump -> kingpin roar
        thumpL = make_pose(
            hips=(-2, 0, -6), spine=(-4, 0, -6), chest=(-6, 0, -6), head=(-6, 0, 8),
            shL=(6, 14), uaL=(46, 52, 22), faL=(134, 20),
            shR=(2, -4), uaR=(64, 12, 12), faR=(68, 14),
            thL=(14, 14, 12), knL=20, ftL=6, thR=(-10, 14, 14), knR=18, ftR=-6,
        )
        thumpR = make_pose(
            hips=(-2, 0, 6), spine=(-4, 0, 6), chest=(-6, 0, 6), head=(-6, 0, -8),
            shL=(2, -4), uaL=(64, 12, 12), faL=(68, 14),
            shR=(6, 14), uaR=(46, 52, 22), faR=(134, 20),
            thL=(14, 14, 12), knL=20, ftL=6, thR=(-10, 14, 14), knR=18, ftR=-6,
        )
        keys = [(0.0, g), (0.35, thumpL), (0.65, thumpR), (0.95, thumpL), (1.25, thumpR), (1.7, roar_out), (2.4, roar_out), (2.8, g)]

    elif kind == "boss_tide":
        # Kapten Badai: broad seaman swagger pointing forward -> double-fist heave -> battle roar
        point = make_pose(
            hips=(-2, 0, 12), spine=(-4, 0, 10), chest=(-4, 0, 10), head=(-6, 0, -16),
            shR=(8, 14), uaR=(8, 44, 14), faR=(10, 12),
            shL=(0, -6), uaL=(68, -6, 8), faL=(48, 10),
            thL=(18, 14, 12), knL=22, ftL=4, thR=(-14, 14, 16), knR=18, ftR=-6,
        )
        keys = [(0.0, g), (0.5, point), (1.05, raise_both), (1.65, raise_both), (2.05, roar_out), (2.8, g)]

    elif kind == "boss_mystic":
        # Nyi Angin Laut: eerie levitating sea-witch sorcery with graceful sweeping sleeves!
        hover_a = make_pose(
            hips=(-4, 0, 0), spine=(-8, 0, 0), chest=(-10, 0, 0), head=(-14, 0, 0),
            shL=(6, -6), uaL=(18, 10, 32), faL=(36, 42), haL=(-26, 0),
            shR=(6, -6), uaR=(18, 10, 32), faR=(36, 42), haR=(-26, 0),
            thL=(10, 6, 8), knL=24, ftL=-32,
            thR=(16, 6, 8), knR=32, ftR=-36,
        )
        hover_b = over(hover_a, spine=(-14, 0, 0), chest=(-14, 0, 0), uaL=(4, 18, 42), uaR=(4, 18, 42), faL=(24, 52), faR=(24, 52))
        keys = [
            (0.0, RELAXED),
            (0.65, hover_a, (0, 0, 0.12 * H), (), None),
            (1.45, hover_b, (0, 0, 0.22 * H), (), None),
            (2.20, hover_a, (0, 0, 0.12 * H), (), None),
            (2.80, g),
        ]
        # Give Nyi Angin Laut a graceful mystic floating idle stance too!
        m_idle_a = make_pose(
            hips=(-2, 0, -10), spine=(-4, 0, -4), chest=(-4, 0, 4), head=(-4, 0, 10),
            shL=(4, 6), uaL=(48, 32, 22), faL=(64, 34), haL=(-24, 0),
            shR=(4, 6), uaR=(42, 28, 28), faR=(72, 38), haR=(-26, 0),
            thL=(8, 6, 8), knL=14, ftL=-10,
            thR=(-6, 6, 10), knR=16, ftR=-12,
        )
        m_idle_b = over(m_idle_a, uaL=(42, 36, 26), uaR=(36, 32, 32), spine=(-6, 0, -2))
        R("idle", [
            (0.0, m_idle_a, (0, 0, 0.04 * H), (), None),
            (0.8, m_idle_b, (0, 0, 0.09 * H), (), None),
            (1.6, m_idle_a, (0, 0, 0.04 * H), (), None),
        ], loop=True)

    elif kind == "boss_logger":
        # Raja Penebang: rests heavy axe/chainsaw on right shoulder -> overhead heave -> roar
        sh_rest = make_pose(
            hips=(4, 0, -14), spine=(4, 4, -10), chest=(2, 4, -8), head=(-4, -4, 18),
            shR=(12, 4), uaR=(18, 22, 68), faR=(128, 22),
            shL=(0, 4),  uaL=(66, 14, 8), faL=(48, 12),
            thL=(18, 14, 12), knL=24, ftL=6, thR=(-12, 14, 16), knR=20, ftR=-6,
        )
        keys = [(0.0, g), (0.5, sh_rest), (1.2, over(sh_rest, knL=30, knR=26)), (1.65, raise_both), (2.15, roar_out), (2.8, g)]

    elif kind == "boss_volcano":
        # Jagal Merapi: raises magma fists high -> earth-shattering slam -> fiery roar
        smash = make_pose(
            hips=(16, 0, 0), spine=(18, 0, 0), chest=(14, 0, 0), neck=(-10, 0, 0), head=(-12, 0, 0),
            shL=(-4, 18), uaL=(36, 56, -12), faL=(24, 0),
            shR=(-4, 18), uaR=(36, 56, -12), faR=(24, 0),
            thL=(46, 16, 10), knL=62, ftL=16,
            thR=(-20, 16, 14), knR=52, ftR=-14,
        )
        keys = [(0.0, g), (0.5, raise_both), (0.85, smash, (0, -0.08 * H, 0)), (1.45, smash, (0, -0.08 * H, 0)), (1.95, roar_out), (2.8, g)]

    elif kind == "boss_temple":
        # Patih Abadi: regal Javanese bow -> dramatic blade draw overhead -> royal warrior guard
        bow = make_pose(
            hips=(6, 0, 0), spine=(18, 0, 0), chest=(14, 0, 0), head=(14, 0, 0),
            shL=(0, 12), uaL=(60, 44, 18), faL=(126, 26),
            shR=(0, 12), uaR=(60, 44, 18), faR=(126, 26),
            thL=(6, 8, 8), knL=10, ftL=4, thR=(6, 8, 8), knR=10, ftR=4,
        )
        draw = make_pose(
            hips=(6, 0, -24), spine=(2, -4, -18), chest=(-4, -4, -18), head=(2, 4, 32),
            shR=(14, -8), uaR=(-48, 24, 28), faR=(68, 24),
            shL=(4, 12),  uaL=(50, 44, 16), faL=(96, 20), haL=(-26, 0),
            thL=(32, 16, 14), knL=42, ftL=10, thR=(-18, 16, 20), knR=36, ftR=-10,
        )
        keys = [(0.0, RELAXED), (0.75, bow), (1.35, bow), (1.9, draw), (2.4, draw), (2.8, g)]

    else:  # boss_wings (Jenderal Garuda)
        # Arms folded sternly across chest -> throws arms wide showcasing his mechanical eagle wings -> guard
        folded = make_pose(
            hips=(0, 0, 0), spine=(-2, 0, 0), chest=(-2, 0, 0), head=(-6, 0, 0),
            shL=(2, 14), uaL=(52, 48, 16), faL=(124, 0), haL=(10, 0),
            shR=(2, 14), uaR=(52, 48, 16), faR=(124, 0), haR=(10, 0),
            thL=(4, 8, 10), knL=8, ftL=4, thR=(4, 8, 10), knR=8, ftR=4,
        )
        spread = make_pose(
            hips=(-4, 0, 0), spine=(-10, 0, 0), chest=(-12, 0, 0), head=(-14, 0, 0),
            shL=(8, -14), uaL=(18, -22, 24), faL=(24, 28), haL=(-16, 0),
            shR=(8, -14), uaR=(18, -22, 24), faR=(24, 28), haR=(-16, 0),
            thL=(12, 14, 12), knL=16, ftL=4, thR=(12, 14, 12), knR=16, ftR=4,
        )
        keys = [(0.0, folded), (0.9, folded), (1.45, spread), (2.25, spread), (2.8, g)]

    R("intro", keys)


def apply_style(key, arm, H):
    """Applies per-character signature clips directly onto an active armature (used by build_character and restyle)."""
    style = STYLES.get(key)
    if not style:
        return None
    spec = CHARACTER_SPECS.get(key, {})
    pf = spec.get("palm_fwd", 0.0)
    if style == "brawler":
        style_brawler(arm, H, pf)
    elif style == "silat":
        style_silat(arm, H, pf)
    elif style == "agent":
        style_agent(arm, H, pf)
    elif style == "sarung":
        style_sarung(arm, H, pf)
    elif style.startswith("enemy_"):
        style_enemy(arm, H, style, pf)
    else:
        style_boss(arm, H, style, pf)
    return style


def restyle(key):
    style = STYLES[key]
    spec = CHARACTER_SPECS.get(key, {})
    clear_scene()
    bpy.ops.import_scene.gltf(filepath=os.path.join(MODELS, key + ".glb"))
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    mesh = next(o for o in bpy.data.objects if o.type == "MESH" and (o.parent == arm or any(m.type == "ARMATURE" for m in getattr(o, "modifiers", []))))
    arm.animation_data_create()
    arm.animation_data.action = None
    H = spec.get("height", float(mesh.dimensions.z))
    apply_style(key, arm, H)

    for a in bpy.data.actions:
        a.use_fake_user = True

    for lod, path in (("", os.path.join(MODELS, key + ".glb")), ("_lod1", os.path.join(MODELS, key + "_lod1.glb"))):
        if lod:
            before = set(bpy.data.objects)
            bpy.ops.import_scene.gltf(filepath=path)
            new = [o for o in bpy.data.objects if o not in before]
            lod_mesh = next(o for o in new if o.type == "MESH" and any(m.type == "ARMATURE" for m in o.modifiers))
            mesh.data = lod_mesh.data
            for o in new:
                if o.type == "MESH" and o is lod_mesh:
                    o.data = bpy.data.meshes.new("discard")
                bpy.data.objects.remove(o, do_unlink=True)
            bpy.context.view_layer.update()
            arm.animation_data.action = None
        export(mesh, arm, path)
    print(f"{key}: style={style} clips={len(bpy.data.actions)}")


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else list(STYLES)
    for k in argv:
        if k in STYLES:
            restyle(k)
