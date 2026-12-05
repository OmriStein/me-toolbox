"""Calculator registry for the web app.

Each calculator lists its inputs in the order of the worked examples (geometry, material, loads,
analysis settings). The page builds its form from them: 'group' is the worksheet step a field
belongs to, 'adv' fields sit folded under that step (textbook defaults that rarely need touching),
'auto' fields may be left empty and are then filled from the standard tables, and 'hint' is a
short note on what a sensible first guess is. Each run function returns [label, value] rows, one
scalar per row, so every result can be pinned, compared and solved for.
"""
import csv
import json
import math
import os

from me_toolbox.fasteners import Bolt, BoltPattern, ThreadedFastener
from me_toolbox.fatigue import EnduranceLimit, FailureCriteria, FatigueAnalysis
from me_toolbox.gears import HelicalGear, SpurGear, Transmission
import me_toolbox.springs.spring as spring_module
from me_toolbox.springs import ExtensionSpring, HelicalCompressionSpring, HelicalTorsionSpring, Spring

CALCULATORS = {}

FAIL_CRITERIA = ['modified goodman', 'soderberg', 'gerber', 'asme-elliptic']
SURFACES = ['ground', 'machined', 'cold-drawn', 'hot-rolled', 'as forged']
STRESS_TYPES = ['bending', 'axial', 'torsion', 'shear', 'multiple']
ENCLOSURES = ['open gearing', 'commercial enclosed', 'precision enclosed', 'extra precision enclosed']
GEAR_MATERIALS = ['steel', 'malleable iron', 'nodular iron', 'cast iron', 'aluminum bronze', 'tin bronze']
DRIVERS = ['uniform', 'light shock', 'medium shock']
DRIVEN = ['uniform', 'moderate shock', 'heavy shock']
GRADES = ['4.6', '4.8', '5.8', '8.8', '9.8', '10.9', '12.9']
END_TYPES = ['plain', 'plain and ground', 'squared or closed', 'squared and ground']

# Shigley Table 10-5 (G, E in MPa; music and hard-drawn wire by diameter band, upper bound in mm)
# and Table 10-6 (max torsional stress before set removal, % of Sut).
WIRE = {
    'music wire': ([(0.81, 82.7e3, 203.4e3), (1.6, 81.7e3, 200e3), (3.18, 81.0e3, 196.5e3),
                    (math.inf, 80.0e3, 193e3)], 45),
    'hard-drawn wire': ([(0.81, 80.7e3, 198.6e3), (1.6, 80.0e3, 197.9e3), (3.18, 79.3e3, 197.2e3),
                         (math.inf, 78.6e3, 196.5e3)], 45),
    'oq&t wire': ([(math.inf, 77.2e3, 196.5e3)], 50),
    'chrome-vanadium wire': ([(math.inf, 77.2e3, 203.4e3)], 50),
    'chrome-silicon wire': ([(math.inf, 77.2e3, 203.4e3)], 50),
    '302 stainless wire': ([(math.inf, 69.0e3, 193e3)], 35),
    'phosphore-bronze wire': ([(math.inf, 41.4e3, 103.4e3)], 35),
}
SPRING_MATERIALS = list(WIRE) + ['custom']

# ISO metric coarse pitch by nominal diameter [mm]
COARSE_PITCH = {1.6: 0.35, 2: 0.4, 2.5: 0.45, 3: 0.5, 4: 0.7, 5: 0.8, 6: 1, 8: 1.25, 10: 1.5, 12: 1.75,
                14: 2, 16: 2, 20: 2.5, 24: 3, 30: 3.5, 36: 4}


def num(name, label, default, unit='', when=None, adv=False, auto=None, hint=''):
    """when=[field, value]: shown only while that field has that value.
    auto: text shown in an empty field, which then means 'take it from the tables'."""
    return {'name': name, 'label': label, 'type': 'number', 'default': '' if auto else default,
            'unit': unit, 'when': when, 'adv': adv, 'auto': auto, 'hint': hint}


def choice(name, label, default, options, adv=False, hint='', when=None):
    return {'name': name, 'label': label, 'type': 'choice', 'default': default, 'options': options,
            'adv': adv, 'hint': hint, 'when': when}


def flag(name, label, default=False, adv=False, hint=''):
    return {'name': name, 'label': label, 'type': 'bool', 'default': default, 'adv': adv, 'hint': hint}


def table(name, label, default, columns, when=None, hint=''):
    """A list of rows (e.g. clamped layers); columns = [[heading, unit], ...]."""
    return {'name': name, 'label': label, 'type': 'json', 'default': default, 'columns': columns,
            'when': when, 'hint': hint}


def group(title, *fields):
    return [{**f, 'group': title} for f in fields]


def calculator(domain, title, *groups):
    def register(fn):
        CALCULATORS[fn.__name__] = {'id': fn.__name__, 'domain': domain, 'title': title,
                                    'inputs': [f for g in groups for f in g], 'run': fn}
        return fn
    return register


def pick(v, prefix):
    """Keyword arguments for the fields whose names start with prefix (prefix removed)."""
    return {k[len(prefix):]: val for k, val in v.items() if k.startswith(prefix)}


def first(*values):
    """The first value that is set (auto fields arrive as None when left empty)."""
    return next(x for x in values if x is not None)


# ---------------------------------------------------------------- fasteners

def coarse_pitch(d):
    """ISO coarse pitch of the nearest standard size at or below d."""
    sizes = [s for s in COARSE_PITCH if s <= d]
    return COARSE_PITCH[max(sizes)] if sizes else COARSE_PITCH[1.6]


def standard_thread_length(d, L):
    """Shigley Table 8-7, metric: LT = 2d + 6 (L <= 125), 2d + 12 (L <= 200), 2d + 25; at most L."""
    return min(L, 2 * d + (6 if L <= 125 else 12 if L <= 200 else 25))


def make_bolt(v):
    d, L = v['diameter'], v['length']
    Sy, Sut, Sp = Bolt.get_strength_prop(d, v['grade'])
    pitch = first(v['pitch'], coarse_pitch(d))
    Lt = first(v['thread_length'], standard_thread_length(d, L))
    return Bolt(d, pitch, L, Lt, Sy, Sut, Sp, v['E'])


def bolt_group(length=50, diameter=12, grade='8.8'):
    return group(
        'Bolt',
        num('diameter', 'Nominal diameter d', diameter, 'mm', hint='M size, e.g. 10 for M10'),
        choice('grade', 'Property class', grade, GRADES, hint='8.8 is the usual default'),
        num('length', 'Bolt length L', length, 'mm', hint='under the head'),
        num('pitch', 'Thread pitch', 0, 'mm', adv=True, auto='ISO coarse'),
        num('thread_length', 'Thread length LT', 0, 'mm', adv=True, auto='standard 2d + 6'),
        num('E', 'Bolt elastic modulus E', 207000, 'MPa', adv=True))


def bolt_rows(b):
    return [['Proof strength Sp', b.proof_strength], ['Ultimate strength Sut', b.tensile_strength],
            ['Pitch used', b.pitch], ['Thread length used', b.thread_length],
            ['Stress area At', b.stress_area], ['Proof load Fp', b.proof_load]]


LAYERS = [['Thickness', 'mm'], ['E', 'MPa']]


@calculator('Fasteners', 'Bolt tightening',
            bolt_group(length=50, diameter=16),
            group('Tightening',
                  flag('reused', 'Joint will be taken apart and reused',
                       hint='reused: preload 75% of proof load, permanent: 90%'),
                  num('thread_friction', 'Thread friction μ', 0.15, adv=True, hint='0.15 dry steel'),
                  num('collar_friction', 'Collar friction μc', 0.15, adv=True)))
def bolt(v):
    b = make_bolt(v)
    preload = b.estimate_preload(bool(v['reused']))
    return [['Recommended preload Fi', preload],
            ['Tightening torque', b.preload2torque(preload, v['thread_friction'], v['collar_friction']) / 1000],
            *bolt_rows(b), ['Minor diameter', b.minor_diameter], ['Pitch diameter', b.pitch_diameter],
            ['Head diameter', b.head_diameter], ['Shank length', b.shank_length]]


@calculator('Fasteners', 'Single bolted joint',
            bolt_group(length=55, diameter=12, grade='9.8'),
            group('Clamped parts',
                  table('layers', 'Layers, head side first', [[25, 153000], [7, 128000], [25, 207000]], LAYERS,
                        hint='steel 207 GPa, cast iron ~100-150, aluminium ~71'),
                  flag('nut', 'Through bolt with nut', False, hint='off: screwed into the last layer')),
            group('Load',
                  num('external_force', 'External tensile load P', 10000, 'N'),
                  num('preload', 'Preload Fi', 0, 'N', auto='75% of proof load')))
def threaded_fastener(v):
    b = make_bolt(v)
    f = ThreadedFastener(b, v['layers'], v['nut'], v['preload'])
    P = v['external_force']
    sf = f.safety_factors(P)
    return [['Separation safety factor n0', sf['n0']], ['Load safety factor nL', sf['nL']],
            ['Proof safety factor np', sf['np']],
            ['Preload Fi', f.preload], ['Joint constant C', f.fastener_stiffness],
            ['Bolt load Fb', f.bolt_load(P)], ['Member load Fm', f.member_load(P)],
            ['Grip length', f.grip_length], ['Bolt stiffness kb', f.bolt_stiffness],
            ['Member stiffness km', f.member_stiffness], *bolt_rows(b)]


AXES = ['horizontal through centre', 'vertical through centre', 'bottom bolt row', 'left bolt column']


def pattern_points(v):
    """Bolt (x, y) positions: a rows x columns grid or bolt circle centred on (0, 0), or a list."""
    if v['pattern'] == 'custom':
        return [[float(x), float(y)] for x, y in v['points']]
    if v['pattern'] == 'bolt circle':
        n, R = int(v['count']), v['circle_diameter'] / 2
        return [[round(R * math.cos(2 * math.pi * i / n), 9) + 0.0, round(R * math.sin(2 * math.pi * i / n), 9) + 0.0]
                for i in range(n)]
    rows, cols = int(v['rows']), int(v['columns'])
    return [[(c - (cols - 1) / 2) * v['x_spacing'], (r - (rows - 1) / 2) * v['y_spacing']]
            for r in range(rows) for c in range(cols)]


def pattern_axis(points, which):
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    w, h = (x1 - x0) or 1, (y1 - y0) or 1  # a single row or column still needs a line
    return {AXES[0]: [[x0, 0], [x0 + w, 0]], AXES[1]: [[0, y0], [0, y0 + h]],
            AXES[2]: [[x0, y0], [x0 + w, y0]], AXES[3]: [[x0, y0], [x0, y0 + h]]}[which]


def xy_text(points):
    return '  '.join(f'({x:.4g}, {y:.4g})' for x, y in points)


@calculator('Fasteners', 'Bolt pattern',
            group('Layout',
                  choice('pattern', 'Layout', 'grid', ['grid', 'bolt circle', 'custom']),
                  num('rows', 'Rows', 2, when=['pattern', 'grid']),
                  num('columns', 'Columns', 2, when=['pattern', 'grid']),
                  num('x_spacing', 'Spacing along x', 60, 'mm', when=['pattern', 'grid']),
                  num('y_spacing', 'Spacing along y', 40, 'mm', when=['pattern', 'grid']),
                  num('count', 'Number of bolts', 6, when=['pattern', 'bolt circle']),
                  num('circle_diameter', 'Bolt circle diameter', 100, 'mm', when=['pattern', 'bolt circle']),
                  table('points', 'Bolt positions', [[20, 45], [-20, 45], [0, 15]], [['x', 'mm'], ['y', 'mm']],
                        when=['pattern', 'custom']),
                  choice('axis', 'Tipping edge', AXES[0], AXES, hint='the edge the bracket would pivot on')),
            bolt_group(length=33, diameter=10, grade='9.8'),
            group('Clamped parts',
                  table('layers', 'Layers, head side first', [[5, 207000], [10, 207000]], LAYERS),
                  flag('nut', 'Through bolts with nuts', True)),
            group('Load',
                  num('Fx', 'Force Fx (in plane)', 0, 'N'), num('Fy', 'Force Fy (in plane)', -8500, 'N'),
                  num('Fz', 'Force Fz (pulls bolts out)', 0, 'N'),
                  num('force_x', 'Load point x', 0, 'mm'), num('force_y', 'Load point y', 0, 'mm'),
                  num('force_z', 'Load point height above the joint', 100, 'mm', hint='lever arm for tipping'),
                  choice('shear_location', 'Shear plane through', 'shank', ['shank', 'thread'], adv=True)))
def bolt_pattern(v):
    # shortcut: fatigue_safety_factor is left out, BoltPattern.variable_loading_stresses sets a
    # scalar force that bolt_load cannot index, upgrade when that library bug is fixed
    points = pattern_points(v)
    if len(points) < 2:
        raise ValueError('A bolt pattern needs at least 2 bolts')
    axis = pattern_axis(points, v['axis'])
    (ax, ay), (bx, by) = axis
    if all(abs((bx - ax) * (y - ay) - (by - ay) * (x - ax)) < 1e-9 for x, y in points):
        raise ValueError('All bolts lie on the tipping edge, choose another edge')
    b = make_bolt(v)
    fasteners = [ThreadedFastener(b, v['layers'], v['nut']) for _ in points]
    bp = BoltPattern(fasteners, [[x, y, 0] for x, y in points], [v['Fx'], v['Fy'], v['Fz']],
                     [v['force_x'], v['force_y'], v['force_z']], axis, v['shear_location'])
    return [['Load safety factor nL', bp.load_safety_factor()],
            ['Separation safety factor n0', bp.separation_safety_factor()],
            ['Proof safety factor np', bp.proof_safety_factor()],
            ['Highest bolt load Fb', max(bp.bolt_load)],
            ['Highest equivalent stress', max(bp.equivalent_stresses)],
            ['Highest shear stress', max(bp.shear_stress)],
            ['Preload Fi (each)', fasteners[0].preload], *bolt_rows(b),
            ['Bolt positions (x, y) [mm]', xy_text(points)], ['Tipping axis [mm]', xy_text(axis)]]


# ---------------------------------------------------------------- fatigue

@calculator('Fatigue', 'Endurance limit (Marin factors)',
            group('Material',
                  num('Sut', 'Ultimate strength Sut', 600, 'MPa'),
                  num('unmodified_Se', "Test-bar endurance limit Se'", 0, 'MPa', auto='0.5 Sut (steel)')),
            group('Part',
                  num('diameter', 'Diameter at the critical section', 20, 'mm'),
                  choice('surface_finish', 'Surface finish', 'machined', SURFACES),
                  choice('stress_type', 'Loading', 'bending', STRESS_TYPES),
                  flag('rotating', 'Rotating shaft', True)),
            group('Conditions',
                  num('reliability', 'Reliability', 90, '%'),
                  num('temp', 'Temperature', 20, '°C', adv=True),
                  num('max_normal_stress', 'Max normal stress (axial check)', 0, 'MPa', adv=True),
                  num('max_bending_stress', 'Max bending stress (axial check)', 0, 'MPa', adv=True)))
def endurance_limit(v):
    Se0 = first(v['unmodified_Se'], EnduranceLimit.unmodified_Se(v['Sut'], 'steel'))
    el = EnduranceLimit(Se0, v['Sut'], v['surface_finish'], v['rotating'],
                        v['max_normal_stress'], v['max_bending_stress'], v['stress_type'],
                        v['temp'], v['reliability'], diameter=v['diameter'])
    return [['Modified Se', el.modified], ["Se' used", Se0],
            ['Ka (surface)', el.Ka], ['Kb (size)', el.Kb], ['Kc (load)', el.Kc],
            ['Kd (temperature)', el.Kd], ['Ke (reliability)', el.Ke], ['Kf (miscellaneous)', el.Kf]]


@calculator('Fatigue', 'Fatigue safety factor',
            group('Material',
                  num('Sut', 'Ultimate strength Sut', 600, 'MPa'), num('Sy', 'Yield strength Sy', 420, 'MPa'),
                  num('Se', 'Modified endurance limit Se', 250, 'MPa', hint='from the endurance limit calculator'),
                  flag('ductile', 'Ductile material', True, adv=True)),
            group('Stresses',
                  num('alt_bending', 'Alternating bending σa', 100, 'MPa'),
                  num('mean_bending', 'Mean bending σm', 50, 'MPa'),
                  num('alt_torsion', 'Alternating torsion τa', 0, 'MPa'),
                  num('mean_torsion', 'Mean torsion τm', 0, 'MPa'),
                  num('alt_normal', 'Alternating axial', 0, 'MPa', adv=True),
                  num('mean_normal', 'Mean axial', 0, 'MPa', adv=True),
                  choice('stress_type', 'Loading', 'bending', STRESS_TYPES, adv=True)),
            group('Notch',
                  num('Kf_bending', 'Kf bending', 1.5, hint='1 = no notch'),
                  num('Kf_torsion', 'Kf torsion', 1.5),
                  num('Kf_normal', 'Kf axial', 1.5, adv=True),
                  num('z', 'Basquin exponent z (cycles)', -3, adv=True)))
def fatigue_analysis(v):
    fa = FatigueAnalysis(v['Se'], v['stress_type'], v['ductile'], v['Sut'], v['Sy'],
                         v['Kf_bending'], v['Kf_normal'], v['Kf_torsion'], v['alt_bending'],
                         v['alt_normal'], v['alt_torsion'], v['mean_bending'], v['mean_normal'],
                         v['mean_torsion'])
    return [['Modified Goodman nf', fa.modified_goodman], ['Gerber nf', fa.gerber],
            ['ASME-elliptic nf', fa.ASME_elliptic], ['Soderberg nf', fa.soderberg],
            ['Langer static safety factor', fa.langer_static_yield],
            ['Alternating equivalent stress', fa.calc_alt_eq_stress()],
            ['Mean equivalent stress', fa.calc_mean_eq_stress()],
            ['Cycles to failure', fa.num_of_cycles(v['z'])[0]]]


@calculator('Fatigue', 'Failure criteria (Haigh diagram)',
            group('Material',
                  num('Sut', 'Ultimate strength Sut', 600, 'MPa'), num('Sy', 'Yield strength Sy', 420, 'MPa'),
                  num('Se', 'Endurance limit Se', 250, 'MPa')),
            group('Stress state',
                  num('alt', 'Alternating equivalent stress', 100, 'MPa'),
                  num('mean', 'Mean equivalent stress', 50, 'MPa'),
                  choice('criterion', 'Criterion', 'modified goodman', FAIL_CRITERIA)))
def failure_criteria(v):
    nf, nl = FailureCriteria.get_safety_factors(v['Sy'], v['Sut'], v['Se'], v['alt'], v['mean'],
                                                v['criterion'])
    return [['Fatigue safety factor nf', nf], ['Yield (first cycle) safety factor nl', nl]]


# ---------------------------------------------------------------- gears

def gear_groups(p, rpm_group):
    """The pinion's inputs; the mating gear is built from it and the ratio, as in the examples."""
    return [
        group('Geometry',
              choice('gear_type', 'Gear type', 'spur', ['spur', 'helical']),
              num(p + 'modulus', 'Module m', 4, 'mm'),
              num(p + 'teeth_num', 'Teeth N (pinion)', 25, hint='17 or more avoids undercut at 20°'),
              num(p + 'width', 'Face width F', 25, 'mm', hint='3 to 5 circular pitches (≈ 9-16 m)'),
              num(p + 'pressure_angle', 'Pressure angle', 25, 'deg'),
              num('helix_angle', 'Helix angle', 20, 'deg', when=['gear_type', 'helical'])),
        group('Material',
              choice(p + 'material', 'Material', 'steel', GEAR_MATERIALS),
              num(p + 'hardness', 'Hardness', 400, 'HB'),
              num(p + 'grade', 'AGMA grade (1 or 2)', 2, adv=True),
              flag(p + 'nitriding', 'Nitrided', adv=True), flag(p + 'case_carb', 'Case carburized', adv=True)),
        rpm_group,
        group('Accuracy and mounting',
              num(p + 'Qv', 'Quality number Qv', 11, adv=True, hint='5-7 commercial, 8-12 precision'),
              choice(p + 'enclosure', 'Enclosure', 'extra precision enclosed', ENCLOSURES, adv=True),
              num(p + 'bearing_span', 'Bearing span', 10, 'mm', adv=True),
              num(p + 'pinion_offset', 'Pinion offset from mid-span', 2, 'mm', adv=True),
              flag(p + 'crowned', 'Crowned teeth', adv=True), flag(p + 'adjusted', 'Adjusted at assembly', True, adv=True),
              flag(p + 'sensitive_use', 'Sensitive use (noise, vibration)', True, adv=True))]


def make_gear(v, prefix, helical):
    kwargs = pick(v, prefix)
    kwargs['grade'] = int(kwargs['grade'])
    kwargs['teeth_num'] = int(kwargs['teeth_num'])
    kwargs['number_of_cycles'] = kwargs.get('number_of_cycles') or 0
    if helical:
        return HelicalGear(**kwargs, helix_angle=v['helix_angle'])
    return SpurGear(**kwargs)


@calculator('Gears', 'Gear pair (AGMA)',
            group('Duty',
                  num('power', 'Power', 50000, 'W'),
                  num('p_rpm', 'Pinion speed', 1500, 'rpm'),
                  num('gear_ratio', 'Gear ratio', 3.1, hint='gear teeth / pinion teeth'),
                  choice('driving_machine', 'Driven by', 'light shock', DRIVERS, hint='electric motor = uniform'),
                  choice('driven_machine', 'Driving', 'moderate shock', DRIVEN)),
            *gear_groups('p_', group(
                'Life and safety',
                num('p_work_hours', 'Required life', 1000, 'h', hint='1000 h at 1500 rpm = 9e7 cycles'),
                num('p_number_of_cycles', 'Required life in cycles', 0, adv=True, auto='from hours'),
                num('reliability', 'Reliability', 0.999, adv=True, hint='0.9 to 0.9999'),
                num('SF', 'Bending safety factor SF', 1.1, adv=True),
                num('SH', 'Contact safety factor SH', 1, adv=True),
                num('oil_temp', 'Oil temperature', 65, '°C', adv=True))))
def transmission(v):
    helical = v['gear_type'] == 'helical'
    pinion = make_gear(v, 'p_', helical)
    t = Transmission(v['driving_machine'], v['driven_machine'], v['oil_temp'], v['reliability'],
                     v['power'], v['SF'], pinion, gear_ratio=v['gear_ratio'], SH=v['SH'])
    gear = t.gear2
    rows = []
    for name, g in (('pinion', pinion), ('gear', gear)):
        rows += [[f'Bending safety ({name})', t.allowed_bending_stress(g) / t.bending_stress(g)],
                 [f'Contact safety ({name})', t.allowed_contact_stress(g) / t.contact_stress(g)]]
    return [*rows, ['Centre distance', t.centers_distance], ['Gear teeth', gear.teeth_num],
            ['Pitch diameter (pinion)', pinion.pitch_diameter], ['Pitch diameter (gear)', gear.pitch_diameter],
            ['Pitch-line velocity', pinion.tangent_velocity],
            ['Bending stress (pinion)', t.bending_stress(pinion)],
            ['Allowed bending stress (pinion)', t.allowed_bending_stress(pinion)],
            ['Contact stress', t.contact_stress(pinion)],
            ['Allowed contact stress', t.allowed_contact_stress(pinion)],
            ['Min face width for bending', t.minimum_width_for_bending(pinion)],
            ['Min face width for contact', t.minimum_width_for_contact(pinion)],
            ['Min hardness (pinion)', t.minimal_hardness(pinion)],
            ['Life (pinion)', t.life_expectency(pinion)],
            ['Kv (dynamic)', pinion.Kv], ['Ko (overload)', t.Ko], ['KH (load distribution)', pinion.KH],
            ['YN (pinion bending life)', pinion.YN], ['ZN (pinion contact life)', pinion.ZN],
            ['ZE (elastic)', t.ZE], ['No undercut', t.check_undercut()]]


@calculator('Gears', 'Single gear (AGMA factors)',
            *gear_groups('s_', group('Speed and life',
                                     num('s_rpm', 'Speed', 1500, 'rpm'),
                                     num('s_work_hours', 'Required life', 10000, 'h'),
                                     num('s_number_of_cycles', 'Required life in cycles', 0, adv=True,
                                         auto='from hours'))))
def single_gear(v):
    g = make_gear(v, 's_', helical=v['gear_type'] == 'helical')
    return [['Pitch diameter', g.pitch_diameter], ['Pitch-line velocity', g.tangent_velocity],
            ['Kv (dynamic)', g.Kv], ['Ks (size)', g.Ks], ['KH (load distribution)', g.KH],
            ['St (bending strength)', g.St], ['Sc (contact strength)', g.Sc],
            ['ZR (surface finish)', g.ZR]]  # YN/ZN need a mating gear: shown in the gear pair


# ---------------------------------------------------------------- springs

def wire_range(material):
    path = os.path.join(os.path.dirname(spring_module.__file__), 'tables', 'ultimate _tensile_strength.csv')
    with open(path, newline='') as f:
        rows = [r for r in csv.DictReader(f) if r['type'] == material]
    return min(float(r['min_d_mm']) for r in rows), max(float(r['max_d_mm']) for r in rows)


def spring_material(v, d):
    """Sut, G, E and the Table 10-6 shear yield % for the chosen wire (or the custom values)."""
    if v['material'] == 'custom':
        return v['Sut'], v['G'], v['E'], 45
    bands, yield_pct = WIRE[v['material']]
    _, G, E = next(b for b in bands if d <= b[0])
    try:
        Sut = Spring.material_prop(v['material'], d)
    except ValueError:
        lo, hi = wire_range(v['material'])
        raise ValueError(f"{v['material']} is drawn from d = {lo} to {hi} mm, d = {d:g} mm is outside "
                         "that range: change d or the material") from None
    return Sut, G, E, yield_pct


def material_group(*extra):
    return group('Material',
                 choice('material', 'Wire', 'music wire', SPRING_MATERIALS,
                        hint='Sut, G and E come from Shigley tables 10-4 and 10-5'),
                 num('Sut', 'Ultimate strength Sut', 1800, 'MPa', when=['material', 'custom']),
                 num('G', 'Shear modulus G', 79300, 'MPa', when=['material', 'custom']),
                 num('E', 'Elastic modulus E', 203000, 'MPa', when=['material', 'custom']),
                 *extra)


def material_rows(Sut, G, E):
    return [['Sut used', Sut], ['G used', G], ['E used', E]]


def fatigue_group(criterion):
    return group('Fatigue',
                 choice('criterion', 'Failure criterion', criterion, FAIL_CRITERIA),
                 num('reliability', 'Reliability', 90, '%', adv=True),
                 flag('shot_peened', 'Shot peened', adv=True))


@calculator('Springs', 'Compression spring',
            group('Geometry',
                  num('wire_diameter', 'Wire diameter d', 6, 'mm'),
                  num('spring_diameter', 'Mean coil diameter D', 50, 'mm', hint='keep D/d between 4 and 12'),
                  choice('end_type', 'Ends', 'squared and ground', END_TYPES)),
            material_group(
                num('shear_yield_percent', 'Torsional yield, % of Sut', 0, '%', adv=True, auto='Table 10-6'),
                flag('set_removed', 'Set removed', adv=True, hint='not for cyclic loading')),
            group('Load',
                  num('max_force', 'Max force Fmax', 500, 'N'),
                  num('Fmin', 'Min force Fmin', 100, 'N'),
                  num('spring_rate', 'Spring rate k', 6, 'N/mm')),
            fatigue_group('modified goodman'),
            group('Buckling',
                  choice('anchors', 'End support', 'fixed-hinged',
                         ['fixed-fixed', 'fixed-hinged', 'hinged-hinged', 'clamped-free'])))
def compression_spring(v):
    d = v['wire_diameter']
    Sut, G, E, pct = spring_material(v, d)
    s = HelicalCompressionSpring(v['max_force'], d, v['spring_diameter'], Sut,
                                 first(v['shear_yield_percent'], pct), G, E, v['end_type'],
                                 v['spring_rate'], v['set_removed'], v['shot_peened'])
    nf, nl, N, Sf = s.fatigue_analysis(v['max_force'], v['Fmin'], v['reliability'], v['criterion'])
    buckles, safe_L = s.buckling(v['anchors'])
    return [['Fatigue safety factor nf', nf], ['Static safety factor', s.static_analysis()],
            ['Safety factor at solid', s.static_analysis(solid=True)],
            ['Does not buckle', not buckles], ['Design checks pass', s.check_design()],
            ['Spring index C', s.spring_index], ['Active coils Na', s.active_coils],
            ['Free length L0', s.free_length], ['Solid length Ls', s.solid_length], ['Pitch', s.pitch],
            ['Max shear stress', s.max_shear_stress], ['Cycles to failure', N],
            ['Max free length (no buckling)', safe_L], *material_rows(Sut, G, E)]


@calculator('Springs', 'Extension spring',
            group('Geometry',
                  num('wire_diameter', 'Wire diameter d', 0.9, 'mm'),
                  num('spring_diameter', 'Mean coil diameter D', 5.4, 'mm', hint='keep D/d between 4 and 12'),
                  num('hook_r1', 'Hook bend radius r1', 0, 'mm', adv=True, auto='D/2'),
                  num('hook_r2', 'Hook side radius r2', 0, 'mm', adv=True, auto='2d')),
            material_group(
                num('body_yield', 'Body torsional yield, % of Sut', 45, '%', adv=True),
                num('hook_normal_yield', 'Hook bending yield, % of Sut', 75, '%', adv=True),
                num('hook_shear_yield', 'Hook torsional yield, % of Sut', 40, '%', adv=True)),
            group('Load',
                  num('max_force', 'Max force Fmax', 22, 'N'), num('min_force', 'Min force Fmin', 7, 'N'),
                  num('initial_tension', 'Initial tension Fi', 5, 'N'),
                  num('spring_rate', 'Spring rate k', 3.1, 'N/mm')),
            fatigue_group('gerber'))
def extension_spring(v):
    d, D = v['wire_diameter'], v['spring_diameter']
    Sut, G, E, _ = spring_material(v, d)
    s = ExtensionSpring(v['max_force'], v['initial_tension'], d, D, first(v['hook_r1'], D / 2),
                        first(v['hook_r2'], 2 * d), Sut, v['body_yield'], v['hook_normal_yield'],
                        v['hook_shear_yield'], G, E, v['spring_rate'], v['shot_peened'])
    ns = s.static_analysis()
    fat = s.fatigue_analysis(v['max_force'], v['min_force'], v['reliability'], v['criterion'])
    return [['Body fatigue nf', fat['body']['nf']], ['Hook bending fatigue nf', fat['hook_normal']['nf']],
            ['Hook torsion fatigue nf', fat['hook_shear']['nf']],
            ['Body static safety factor', ns['n_body']], ['Hook bending static safety factor', ns['n_hook_normal']],
            ['Hook torsion static safety factor', ns['n_hook_shear']],
            ['Design checks pass', s.check_design()],
            ['Free length L0', s.free_length], ['Body coils', s.body_coils],
            ['Max body shear stress', s.max_body_shear_stress], ['Max hook normal stress', s.max_hook_normal_stress],
            ['Max hook shear stress', s.max_hook_shear_stress],
            ['Cycles to failure (weakest)', min(fat[k]['N'] for k in fat)], *material_rows(Sut, G, E)]


@calculator('Springs', 'Torsion spring',
            group('Geometry',
                  num('wire_diameter', 'Wire diameter d', 1.8, 'mm'),
                  num('spring_diameter', 'Mean coil diameter D', 13.2, 'mm'),
                  num('leg1', 'Leg 1 length', 25, 'mm'), num('leg2', 'Leg 2 length', 25, 'mm'),
                  num('arbor_diameter', 'Arbor (pin) diameter', 8, 'mm')),
            material_group(
                num('yield_percent', 'Bending yield, % of Sut', 0, '%', adv=True, auto='Table 10-6 / 0.577'),
                num('fatigue_percent', 'Fatigue strength, % of Sut', 53, '%', adv=True, hint='Table 10-10'),
                num('density', 'Density', 7850, 'kg/m³', adv=True)),
            group('Load',
                  num('max_moment', 'Max moment Mmax', 565, 'N·mm'),
                  num('min_moment', 'Min moment Mmin', 113, 'N·mm'),
                  num('spring_rate', 'Spring rate k', 525, 'N·mm/rad')),
            fatigue_group('gerber'))
def torsion_spring(v):
    d = v['wire_diameter']
    Sut, G, E, pct = spring_material(v, d)
    s = HelicalTorsionSpring(v['max_moment'], d, v['spring_diameter'], v['leg1'], v['leg2'], Sut,
                             first(v['yield_percent'], pct / 0.577), G, E, v['spring_rate'],
                             v['arbor_diameter'], v['shot_peened'], v['density'])
    nf, ns, N, Sf = s.fatigue_analysis(v['max_moment'], v['min_moment'], v['fatigue_percent'],
                                       v['reliability'], v['criterion'])
    return [['Fatigue safety factor nf', nf], ['Static safety factor', s.static_analysis()],
            ['Design checks pass', s.check_design()], ['Arbor clearance', s.clearance],
            ['Active coils', s.active_coils], ['Free length', s.free_length],
            ['Loaded diameter', s.loaded_diameter], ['Max stress', s.max_stress],
            ['Max angular deflection', s.max_angular_deflection], ['Cycles to failure', N],
            ['Weight', s.weight], *material_rows(Sut, G, E)]


def run(calc_id, raw_values):
    """Convert form values to Python types and run one calculator. Returns result pairs."""
    spec = CALCULATORS[calc_id]
    values = {}
    for field in spec['inputs']:
        raw = raw_values.get(field['name'], field['default'])
        if field['type'] == 'json':
            values[field['name']] = json.loads(raw) if isinstance(raw, str) else raw
        elif field['type'] == 'number':
            # an empty auto field (or the old 0 = auto convention) means: use the standard tables
            auto = field.get('auto') and (raw in ('', None) or float(raw) == 0)
            values[field['name']] = None if auto else float(raw)
        else:
            values[field['name']] = raw
    return spec['run'](values)


# Guidance the page shows next to the verdict.
# intro: what the calculator answers. levers: [input, why, results it helps (regex, '' = any)]; the
# page offers to solve the weakest safety factor with each lever. tips: advice for a failed yes/no
# check. next: [calculator, {its input: this calculator's input or result label}, button text].
GUIDE = {
    'bolt': {
        'intro': 'Pick a bolt and get the preload and tightening torque to put on the drawing.',
        'next': ['threaded_fastener', {'diameter': 'diameter', 'grade': 'grade', 'length': 'length'},
                 'Check this bolt in a joint']},
    'threaded_fastener': {
        'intro': 'One bolt clamping a stack of parts under a tensile load: will the joint open, '
                 'and will the bolt yield?',
        'levers': [['diameter', 'A bigger bolt has more proof load.', 'proof|load'],
                   ['preload', 'More preload keeps the parts clamped, but leaves the bolt less reserve.', 'separation'],
                   ['external_force', 'Find the largest load this joint takes.', '']],
        'next': ['bolt_pattern', {'diameter': 'diameter', 'grade': 'grade', 'length': 'length', 'layers': 'layers'},
                 'Use this bolt in a pattern']},
    'bolt_pattern': {
        'intro': 'Several bolts holding a bracket: shear and tipping load on the worst bolt.',
        'levers': [['diameter', 'Bigger bolts carry more.', ''],
                   ['x_spacing', 'Bolts further apart share a moment with less force each.', ''],
                   ['y_spacing', 'Bolts further from the tipping edge resist it with less force.', ''],
                   ['circle_diameter', 'A larger bolt circle resists the moment with less force.', ''],
                   ['force_z', 'A lower load point means less tipping moment.', '']]},
    'endurance_limit': {
        'intro': 'From the test-bar endurance limit to the one for your part: surface, size, load, '
                 'temperature and reliability.',
        'next': ['fatigue_analysis', {'Se': 'Modified Se', 'Sut': 'Sut'}, 'Use this Se in a fatigue check']},
    'fatigue_analysis': {
        'intro': 'Alternating and mean stresses at a notch, combined into fatigue safety factors.',
        'levers': [['Kf_bending', 'A larger fillet or smoother notch lowers Kf.', ''],
                   ['alt_bending', 'Find the alternating stress this part can take.', ''],
                   ['Se', 'A better finish or material raises Se.', '']],
        'next': ['failure_criteria', {'Sut': 'Sut', 'Sy': 'Sy', 'Se': 'Se', 'alt': 'Alternating equivalent stress',
                                      'mean': 'Mean equivalent stress'}, 'See it on the Haigh diagram']},
    'failure_criteria': {
        'intro': 'One stress state against the failure lines. Drag the point on the diagram.',
        'levers': [['alt', 'Find the alternating stress that just meets the target.', ''],
                   ['Se', 'Find the endurance limit you need.', '']]},
    'transmission': {
        'intro': 'A pinion driving a gear: AGMA bending and pitting checks for both. '
                 'Size the face width and module first, then the hardness.',
        'levers': [['p_width', 'A wider face spreads the load.', ''],
                   ['p_modulus', 'Bigger teeth are stronger in bending and roll on larger diameters.', ''],
                   ['p_hardness', 'Harder gears resist pitting.', 'contact'],
                   ['p_teeth_num', 'More pinion teeth enlarge the gears at the same module.', 'contact']],
        'tips': {'No undercut': 'Add pinion teeth (17 or more at 20°, 12 at 25°) or use a 25° pressure angle.'}},
    'single_gear': {
        'intro': 'The AGMA factors and strengths of one gear, before you pair it.'},
    'compression_spring': {
        'intro': 'Choose wire and coil size for a spring rate and load range, then check fatigue, '
                 'going solid and buckling.',
        'levers': [['wire_diameter', 'Thicker wire lowers the stress fastest.', ''],
                   ['spring_diameter', 'A smaller coil lowers the stress.', ''],
                   ['Fmin', 'A smaller load swing helps fatigue.', 'fatigue']],
        'tips': {'Does not buckle': 'Shorten the free length (stiffer spring or thicker wire), fix both ends, '
                                    'or guide the spring in a bore or over a rod.',
                 'Design checks pass': 'The notes below say which check failed: '
                                       'spring index 4-12, 3-15 active coils, deflection range.'}},
    'extension_spring': {
        'intro': 'Body and hook stresses of an extension spring: the hooks usually fail first.',
        'levers': [['wire_diameter', 'Thicker wire lowers body and hook stress.', ''],
                   ['spring_diameter', 'A smaller coil lowers the stress.', ''],
                   ['min_force', 'A smaller load swing helps fatigue.', 'fatigue']],
        'tips': {'Design checks pass': 'The notes below say which check failed.'}},
    'torsion_spring': {
        'intro': 'Torsion spring on an arbor: bending stress, fatigue and the clearance left as it winds up.',
        'levers': [['wire_diameter', 'Thicker wire lowers the bending stress.', ''],
                   ['spring_diameter', 'A larger coil adds arbor clearance.', 'clearance']],
        'tips': {'Design checks pass': 'The notes say which check failed. Negative clearance means the coil '
                                       'closes onto the arbor: use a thinner arbor or a larger coil.'}},
}


# First-guess hints for fields that have none of their own: 'calculator.field' wins over 'field'.
HINTS = {
    'length': 'grip plus about one diameter for the nut',
    'pitch': 'fine pitch only for thin walls or adjustment',
    'thread_length': 'Shigley table 8-7',
    'E': 'steel 207 000, aluminium 71 000, titanium 114 000',
    'collar_friction': 'same as the thread when unlubricated',
    'nut': '',
    'external_force': 'the part of the load this bolt carries',
    'preload': 'leave empty to use 75% of proof load',
    'rows': '', 'columns': '',
    'x_spacing': 'at least 3d between bolts for wrench room',
    'y_spacing': 'at least 3d between bolts for wrench room',
    'count': '', 'circle_diameter': 'at least 3d between bolts',
    'Fx': 'shear in the joint plane', 'Fy': 'shear in the joint plane', 'Fz': 'tension along the bolts',
    'force_x': 'from the pattern centre', 'force_y': 'from the pattern centre',
    'shear_location': 'thread if the threads reach the shear plane',
    'Sut': 'steel 400-1200 MPa: datasheet, or about 3.4 x HB',
    'Sy': 'datasheet; about 0.7 Sut for quenched and tempered steel',
    'Se': 'about 0.5 Sut times the Marin factors',
    'unmodified_Se': "steel: 0.5 Sut up to Sut = 1400 MPa",
    'diameter': 'smallest diameter at the notch',
    'endurance_limit.diameter': 'diameter at the critical section',
    'reliability': '90% to 99.9%; each extra 9 costs about 8% of Se',
    'temp': 'room temperature: 20',
    'max_normal_stress': 'only for the axial-load check', 'max_bending_stress': 'only for the axial-load check',
    'surface_finish': 'what the critical surface really is, not the drawing',
    'stress_type': '', 'rotating': 'stationary bending uses the A95 area',
    'alt_bending': '(max - min) / 2 at the notch, before Kf',
    'mean_bending': '(max + min) / 2 at the notch, before Kf',
    'alt_torsion': '(max - min) / 2', 'mean_torsion': '(max + min) / 2',
    'Kf_torsion': 'usually a little below Kf bending',
    'alt': 'equivalent alternating stress', 'mean': 'equivalent mean stress',
    'criterion': 'Goodman is safe for design; Gerber fits test data',
    'power': 'motor rating times the service margin',
    'p_rpm': 'motor speed: 1450 or 2900 at 50 Hz',
    'driven_machine': 'conveyor, pump: uniform; crusher: heavy',
    'gear_type': 'helical runs quieter and carries more',
    'p_modulus': 'start with face width / 10', 's_modulus': 'start with face width / 10',
    'p_pressure_angle': '20° standard; 25° for strength',
    'p_material': '', 'p_hardness': 'through hardened 180-400 HB',
    's_hardness': 'through hardened 180-400 HB',
    'p_work_hours': '20 000 h for continuous industrial use',
    's_work_hours': '20 000 h for continuous industrial use',
    'SF': 'AGMA: 1 to 1.5', 'SH': 'AGMA: 1 to 1.5, applies to stress squared',
    'transmission.reliability': 'fraction: 0.99, 0.999',
    'oil_temp': 'below 120 °C needs no correction',
    'wire_diameter': 'start near D / 8, then round to a stock size',
    'end_type': 'squared and ground sits flat and square',
    'material': 'music wire is strongest below 6.5 mm',
    'max_force': 'load at the working (compressed) length',
    'Fmin': 'installed preload; 0 if the spring goes slack',
    'spring_rate': '(Fmax - Fmin) / working stroke',
    'anchors': 'how the ends are held: guided ends buckle less',
    'shot_peened': 'raises fatigue strength about 20%',
    'min_force': 'load at the shortest working length',
    'initial_tension': 'about 10-25% of Fmax for a stock spring',
    'leg1': 'from the coil centre to the load point', 'leg2': 'from the coil centre to the load point',
    'arbor_diameter': 'about 0.9 x the inside coil diameter',
    'max_moment': 'force x leg length at full wind-up',
    'min_moment': 'preload moment; 0 if it goes slack',
    'torsion_spring.spring_rate': 'Mmax / working angle in radians',
    'torsion_spring.spring_diameter': 'leave clearance over the arbor',
    # gear fields, with or without the p_/s_ prefix
    'helix_angle': '15-30°; more angle, more axial thrust',
    'pressure_angle': '20° standard; 25° for strength',
    'grade': 'grade 2 needs certified material and inspection',
    'number_of_cycles': 'leave empty to use hours x rpm x 60',
    'rpm': 'motor speed: 1450 or 2900 at 50 Hz',
    'enclosure': 'a gearbox is commercial enclosed',
    'bearing_span': 'distance between the shaft bearings',
    'pinion_offset': 'gear centre to mid-span; 0 if centred',
    'crowned': 'crowning eases misalignment',
    'nitriding': 'raises contact strength',
    'case_carb': 'case hardened: 55-64 HRC',
    'shear_yield_percent': 'leave empty for Shigley table 10-6',
    'hook_r1': 'leave empty for a standard hook (D/2)',
    'hook_r2': 'leave empty for 2d; larger is safer',
    'body_yield': 'Shigley table 10-7', 'hook_normal_yield': 'Shigley table 10-7',
    'hook_shear_yield': 'Shigley table 10-7',
    'yield_percent': 'leave empty for table 10-6 / 0.577',
    'pattern': 'custom: type the bolt positions',
    'layers': 'steel 207 GPa, aluminium 71, cast iron 100-150',
    'Kf_normal': 'like Kf bending for the same notch',
    'z': 'Shigley: -3 for 10^3 cycles',
    'ductile': 'off for cast iron and other brittle metals',
}


def spec_list():
    """The calculators as plain JSON for the page (no functions)."""
    def hinted(cid, f):
        name = f['name']
        return {**f, 'hint': f.get('hint') or HINTS.get(f'{cid}.{name}') or HINTS.get(name)
                or HINTS.get(name[2:] if name[:2] in ('p_', 's_') else '', '')}
    return [{**{k: c[k] for k in ('id', 'domain', 'title')}, 'inputs': [hinted(c['id'], f) for f in c['inputs']],
             **GUIDE.get(c['id'], {})} for c in CALCULATORS.values()]
