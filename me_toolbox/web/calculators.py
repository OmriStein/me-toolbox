"""Calculator registry for the web app.

Each calculator lists its inputs (the page builds its form from them) and a run function that
builds the library objects and returns [label, value] result pairs. Nested objects (bolts,
gears) use prefixed inputs ('p_' pinion, 'g_' gear, 'bolt_' bolt) or JSON for lists.
"""
import json
import math

from me_toolbox.fasteners import Bolt, BoltPattern, ThreadedFastener
from me_toolbox.fatigue import EnduranceLimit, FailureCriteria, FatigueAnalysis
from me_toolbox.gears import HelicalGear, SpurGear, Transmission
from me_toolbox.springs import ExtensionSpring, HelicalCompressionSpring, HelicalTorsionSpring

CALCULATORS = {}

FAIL_CRITERIA = ['modified goodman', 'soderberg', 'gerber', 'asme-elliptic']
SURFACES = ['ground', 'machined', 'cold-drawn', 'hot-rolled', 'as forged']
STRESS_TYPES = ['bending', 'axial', 'torsion', 'shear', 'multiple']
ENCLOSURES = ['open gearing', 'commercial enclosed', 'precision enclosed', 'extra precision enclosed']
MATERIALS = ['steel', 'malleable iron', 'nodular iron', 'cast iron', 'aluminum bronze', 'tin bronze']
DRIVERS = ['uniform', 'light shock', 'medium shock']
DRIVEN = ['uniform', 'moderate shock', 'heavy shock']
GRADES = ['4.6', '4.8', '5.8', '8.8', '9.8', '10.9', '12.9']
END_TYPES = ['plain', 'plain and ground', 'squared or closed', 'squared and ground']


def num(name, label, default, unit='', when=None):
    """when=[field, value]: the page shows this input only while that field has that value."""
    return {'name': name, 'label': label, 'type': 'number', 'default': default, 'unit': unit, 'when': when}


def choice(name, label, default, options):
    return {'name': name, 'label': label, 'type': 'choice', 'default': default, 'options': options}


def flag(name, label, default=False):
    return {'name': name, 'label': label, 'type': 'bool', 'default': default}


def js(name, label, default):
    return {'name': name, 'label': label, 'type': 'json', 'default': default}


def calculator(domain, title, inputs):
    def register(fn):
        CALCULATORS[fn.__name__] = {'id': fn.__name__, 'domain': domain, 'title': title,
                                    'inputs': inputs, 'run': fn}
        return fn
    return register


def pick(v, prefix):
    """Keyword arguments for the fields whose names start with prefix (prefix removed)."""
    return {k[len(prefix):]: val for k, val in v.items() if k.startswith(prefix)}


def make_bolt(v, p=''):
    Sp, Sut, Sy = Bolt.get_strength_prop(v[p + 'diameter'], v[p + 'grade'])
    return Bolt(v[p + 'diameter'], v[p + 'pitch'], v[p + 'length'], v[p + 'thread_length'],
                Sy, Sut, Sp, v[p + 'E'])


BOLT_INPUTS = [num('diameter', 'Nominal diameter d', 16, 'mm'), num('pitch', 'Thread pitch', 2, 'mm'),
               num('length', 'Bolt length', 50, 'mm'), num('thread_length', 'Thread length', 38, 'mm'),
               choice('grade', 'Grade', '8.8', GRADES), num('E', 'Elastic modulus E', 207000, 'MPa')]


@calculator('Fasteners', 'Bolt geometry, strength and torque', BOLT_INPUTS + [
    num('reused', 'Reused joint (1 = yes, 0 = no)', 0),
    num('preload', 'Preload to convert to torque', 30000, 'N'),
    num('thread_friction', 'Thread friction coefficient', 0.15),
    num('collar_friction', 'Collar friction coefficient', 0.15)])
def bolt(v):
    b = make_bolt(v)
    return [['Height', b.height], ['Minor diameter', b.minor_diameter],
            ['Pitch diameter', b.pitch_diameter], ['Head diameter', b.head_diameter],
            ['Shank length', b.shank_length], ['Stress area At', b.stress_area],
            ['Minor area', b.minor_area], ['Proof load', b.proof_load],
            ['Estimated preload', b.estimate_preload(bool(v['reused']))],
            ['Torque for preload', b.preload2torque(v['preload'], v['thread_friction'],
                                                   v['collar_friction'])]]


@calculator('Fasteners', 'Threaded fastener: stiffness and load sharing', BOLT_INPUTS + [
    js('layers', 'Layers [[thickness, E], ...]', [[20, 200000]]),
    flag('nut', 'Nut used', True),
    num('preload', 'Preload (0 = estimate)', 0, 'N'),
    num('external_force', 'External force', 10000, 'N')])
def threaded_fastener(v):
    preload = v['preload'] or None
    f = ThreadedFastener(make_bolt(v), v['layers'], v['nut'], preload)
    fo = f.safety_factors(v['external_force'])
    return [['Grip length', f.grip_length], ['Bolt stiffness kb', f.bolt_stiffness],
            ['Member stiffness km', f.member_stiffness],
            ['Bolt load', f.bolt_load(v['external_force'])],
            ['Member load', f.member_load(v['external_force'])],
            ['Safety factors', fo]]


AXES = ['horizontal through centre', 'vertical through centre', 'bottom bolt row', 'left bolt column']


def pattern_points(v):
    """Bolt (x, y) positions centred on (0, 0): a rows x columns grid or a bolt circle."""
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


@calculator('Fasteners', 'Bolt pattern: shear and load on a group of bolts', [
    choice('pattern', 'Pattern', 'grid', ['grid', 'bolt circle']),
    num('rows', 'Rows', 2, when=['pattern', 'grid']), num('columns', 'Columns', 2, when=['pattern', 'grid']),
    num('x_spacing', 'Spacing along x', 60, 'mm', when=['pattern', 'grid']),
    num('y_spacing', 'Spacing along y', 40, 'mm', when=['pattern', 'grid']),
    num('count', 'Number of bolts', 6, when=['pattern', 'bolt circle']),
    num('circle_diameter', 'Bolt circle diameter', 100, 'mm', when=['pattern', 'bolt circle']),
    *BOLT_INPUTS,
    num('thickness', 'Clamped thickness', 20, 'mm'), num('member_E', 'Clamped part E', 200000, 'MPa'),
    flag('nut', 'Nut used', True),
    num('Fx', 'Force Fx (in plane)', 0, 'N'), num('Fy', 'Force Fy (in plane)', 0, 'N'),
    num('Fz', 'Force Fz (pulls bolts out)', 5000, 'N'),
    num('force_x', 'Force position x from pattern centre', 0, 'mm'),
    num('force_y', 'Force position y from pattern centre', 0, 'mm'),
    choice('axis', 'Tipping axis', AXES[0], AXES),
    choice('shear_location', 'Shear plane through', 'shank', ['shank', 'thread'])])
def bolt_pattern(v):
    # shortcut: fatigue_safety_factor is left out, BoltPattern.variable_loading_stresses sets a
    # scalar force that bolt_load cannot index, upgrade when that library bug is fixed
    points = pattern_points(v)
    if len(points) < 2:
        raise ValueError('A bolt pattern needs at least 2 bolts')
    axis = pattern_axis(points, v['axis'])
    (ax, ay), (bx, by) = axis
    if all(abs((bx - ax) * (y - ay) - (by - ay) * (x - ax)) < 1e-9 for x, y in points):
        raise ValueError('All bolts lie on the tipping axis, choose another axis')
    fasteners = [ThreadedFastener(make_bolt(v), [[v['thickness'], v['member_E']]], v['nut'])
                 for _ in points]
    bp = BoltPattern(fasteners, [[x, y, 0] for x, y in points], [v['Fx'], v['Fy'], v['Fz']],
                     [v['force_x'], v['force_y'], 0], axis, v['shear_location'])
    return [['Load safety factor', bp.load_safety_factor()],
            ['Separation safety factor', bp.separation_safety_factor()],
            ['Proof safety factor', bp.proof_safety_factor()],
            ['Total shear force', bp.total_shear_force], ['Bolt load', bp.bolt_load],
            ['Bolt positions (x, y) [mm]', xy_text(points)], ['Tipping axis [mm]', xy_text(axis)]]


@calculator('Fatigue', 'Endurance limit with Marin factors', [
    num('unmodified_Se', 'Unmodified endurance limit Se\'', 300, 'MPa'),
    num('Sut', 'Ultimate strength Sut', 600, 'MPa'),
    choice('surface_finish', 'Surface finish', 'machined', SURFACES),
    flag('rotating', 'Rotating bending', True),
    num('max_normal_stress', 'Max normal stress (axial check)', 0, 'MPa'),
    num('max_bending_stress', 'Max bending stress (axial check)', 0, 'MPa'),
    choice('stress_type', 'Stress type', 'bending', STRESS_TYPES),
    num('temp', 'Temperature', 20, '°C'),
    num('reliability', 'Reliability', 90, '%'),
    num('diameter', 'Diameter (size factor)', 20, 'mm')])
def endurance_limit(v):
    el = EnduranceLimit(v['unmodified_Se'], v['Sut'], v['surface_finish'], v['rotating'],
                        v['max_normal_stress'], v['max_bending_stress'], v['stress_type'],
                        v['temp'], v['reliability'], diameter=v['diameter'])
    return [['Ka (surface)', el.Ka], ['Kb (size)', el.Kb], ['Kc (load)', el.Kc],
            ['Kd (temperature)', el.Kd], ['Ke (reliability)', el.Ke], ['Kf (miscellaneous)', el.Kf],
            ['Modified Se', el.modified]]


@calculator('Fatigue', 'Fatigue safety factors for a stress state', [
    num('Se', 'Modified endurance limit Se', 250, 'MPa'),
    choice('stress_type', 'Stress type', 'bending', STRESS_TYPES),
    flag('ductile', 'Ductile material', True),
    num('Sut', 'Ultimate strength Sut', 600, 'MPa'),
    num('Sy', 'Yield strength Sy', 420, 'MPa'),
    num('Kf_bending', 'Kf bending', 1.5), num('Kf_normal', 'Kf normal', 1.5),
    num('Kf_torsion', 'Kf torsion', 1.5),
    num('alt_bending', 'Alternating bending stress', 100, 'MPa'),
    num('alt_normal', 'Alternating normal stress', 0, 'MPa'),
    num('alt_torsion', 'Alternating torsion stress', 0, 'MPa'),
    num('mean_bending', 'Mean bending stress', 50, 'MPa'),
    num('mean_normal', 'Mean normal stress', 0, 'MPa'),
    num('mean_torsion', 'Mean torsion stress', 0, 'MPa'),
    num('z', 'Basquin exponent z (cycles)', -3)])
def fatigue_analysis(v):
    fa = FatigueAnalysis(v['Se'], v['stress_type'], v['ductile'], v['Sut'], v['Sy'],
                         v['Kf_bending'], v['Kf_normal'], v['Kf_torsion'], v['alt_bending'],
                         v['alt_normal'], v['alt_torsion'], v['mean_bending'], v['mean_normal'],
                         v['mean_torsion'])
    return [['Alternating equivalent stress', fa.calc_alt_eq_stress()],
            ['Mean equivalent stress', fa.calc_mean_eq_stress()],
            ['Modified Goodman nf', fa.modified_goodman], ['Soderberg nf', fa.soderberg],
            ['Gerber nf', fa.gerber], ['ASME-elliptic nf', fa.ASME_elliptic],
            ['Langer static nf', fa.langer_static_yield],
            ['Cycles to failure', fa.num_of_cycles(v['z'])]]


@calculator('Fatigue', 'Failure criterion (one stress state)', [
    num('Sy', 'Yield strength Sy', 420, 'MPa'), num('Sut', 'Ultimate strength Sut', 600, 'MPa'),
    num('Se', 'Endurance limit Se', 250, 'MPa'),
    num('alt', 'Alternating equivalent stress', 100, 'MPa'),
    num('mean', 'Mean equivalent stress', 50, 'MPa'),
    choice('criterion', 'Criterion', 'modified goodman', FAIL_CRITERIA)])
def failure_criteria(v):
    nf, nl = FailureCriteria.get_safety_factors(v['Sy'], v['Sut'], v['Se'], v['alt'], v['mean'],
                                                v['criterion'])
    return [['Fatigue safety factor nf', nf], ['Yield (first cycle) safety factor nl', nl]]


GEAR_COMMON = [
    num('modulus', 'Module m', 3, 'mm'), num('teeth_num', 'Teeth N', 20), num('rpm', 'Speed', 1200, 'rpm'),
    num('Qv', 'Quality Qv (5-12)', 8), num('width', 'Face width F', 25, 'mm'),
    num('bearing_span', 'Bearing span', 100, 'mm'), num('pinion_offset', 'Pinion offset', 20, 'mm'),
    choice('enclosure', 'Enclosure', 'commercial enclosed', ENCLOSURES),
    num('hardness', 'Hardness HB', 250, 'HB'), num('pressure_angle', 'Pressure angle', 20, 'deg'),
    num('grade', 'Material grade (1 or 2)', 1), num('work_hours', 'Work hours (0 if cycles set)', 10000),
    num('number_of_cycles', 'Number of cycles (0 if hours set)', 0),
    flag('crowned', 'Crowned teeth'), flag('adjusted', 'Adjusted at assembly'),
    flag('sensitive_use', 'Sensitive use'), flag('nitriding', 'Nitrided'),
    flag('case_carb', 'Case carburized'), choice('material', 'Material', 'steel', MATERIALS)]


def gear_inputs(prefix, label):
    return [{**f, 'name': prefix + f['name'], 'label': f'{label}: {f["label"]}'} for f in GEAR_COMMON]


def make_gear(v, prefix, helical):
    kwargs = pick(v, prefix)
    kwargs['grade'] = int(kwargs['grade'])
    kwargs['teeth_num'] = int(kwargs['teeth_num'])
    if helical:
        return HelicalGear(**kwargs)
    kwargs.pop('helix_angle', None)
    return SpurGear(**kwargs)


def gear_outputs(g):
    return [['Pitch diameter', g.pitch_diameter], ['Tangent velocity', g.tangent_velocity],
            ['Kv (dynamic)', g.Kv], ['Ks (size)', g.Ks], ['KH (load distribution)', g.KH],
            ['St (bending strength)', g.St], ['Sc (contact strength)', g.Sc],
            ['ZR (surface finish)', g.ZR]]  # YN/ZN need a mating gear: shown in the gear pair


@calculator('Gears', 'Single gear (AGMA)', [
    choice('gear_type', 'Gear type', 'spur', ['spur', 'helical'])] + gear_inputs('s_', 'Gear') + [
    num('s_helix_angle', 'Gear: Helix angle (helical only)', 0, 'deg')])
def single_gear(v):
    return gear_outputs(make_gear(v, 's_', helical=v['gear_type'] == 'helical'))


@calculator('Gears', 'Gear pair (transmission) AGMA check', [
    choice('gear_type', 'Gear type', 'spur', ['spur', 'helical']),
    choice('driving_machine', 'Driving machine', 'uniform', DRIVERS),
    choice('driven_machine', 'Driven machine', 'uniform', DRIVEN),
    num('oil_temp', 'Oil temperature', 60, '°C'), num('reliability', 'Reliability (0.9-0.9999)', 0.9),
    num('power', 'Power', 5000, 'W'), num('SF', 'Bending safety factor SF', 1.5),
    num('SH', 'Contact safety factor SH', 1.2), num('gear_ratio', 'Gear ratio (0 = from gear 2)', 0),
    num('helix_angle', 'Helix angle (helical only)', 0, 'deg')]
    + gear_inputs('p_', 'Pinion') + gear_inputs('g_', 'Gear'))
def transmission(v):
    helical = v['gear_type'] == 'helical'
    if helical:
        v['p_helix_angle'] = v['g_helix_angle'] = v['helix_angle']
    if not v['gear_ratio']:
        v['gear_ratio'] = v['g_teeth_num'] / v['p_teeth_num']
    pinion = make_gear(v, 'p_', helical)
    gear = make_gear(v, 'g_', helical)
    t = Transmission(v['driving_machine'], v['driven_machine'], v['oil_temp'], v['reliability'],
                     v['power'], v['SF'], pinion, gear, gear_ratio=v['gear_ratio'], SH=v['SH'])
    return [['Centre distance', t.centers_distance], ['Bending stress (pinion)', t.bending_stress(pinion)],
            ['Allowed bending stress (pinion)', t.allowed_bending_stress(pinion)],
            ['Contact stress', t.contact_stress(pinion)],
            ['Allowed contact stress', t.allowed_contact_stress(pinion)],
            ['Min width for bending', t.minimum_width_for_bending(pinion)],
            ['Min width for contact', t.minimum_width_for_contact(pinion)],
            ['Life (pinion)', t.life_expectency(pinion)], ['Min hardness (pinion)', t.minimal_hardness(pinion)],
            ['YN (pinion bending life)', pinion.YN], ['ZN (pinion contact life)', pinion.ZN],
            ['Ko (overload)', t.Ko], ['Yz (ratio)', t.Yz], ['ZE (elastic)', t.ZE],
            ['Undercut check', t.check_undercut()]]


SPRING_CORE = [num('max_force', 'Max load Fmax', 120, 'N'), num('wire_diameter', 'Wire diameter d', 2.5, 'mm'),
               num('spring_diameter', 'Mean diameter D', 25, 'mm'),
               num('Sut', 'Ultimate strength Sut', 2180, 'MPa'),
               num('shear_yield_percent', 'Shear yield (% of Sut)', 45, '%'),
               num('G', 'Shear modulus G', 79300, 'MPa'), num('E', 'Elastic modulus E', 203000, 'MPa'),
               num('spring_rate', 'Spring rate k', 3.1, 'N/mm')]


@calculator('Springs', 'Helical compression spring', SPRING_CORE + [
    choice('end_type', 'End type', 'squared and ground', END_TYPES),
    num('Fmin', 'Min load Fmin', 40, 'N'), num('reliability', 'Reliability', 90, '%'),
    choice('criterion', 'Fatigue criterion', 'modified goodman', FAIL_CRITERIA),
    choice('anchors', 'Buckling anchors', 'hinged-hinged',
           ['fixed-fixed', 'fixed-hinged', 'hinged-hinged', 'clamped-free']),
    flag('shot_peened', 'Shot peened'), flag('set_removed', 'Set removed')])
def compression_spring(v):
    s = HelicalCompressionSpring(v['max_force'], v['wire_diameter'], v['spring_diameter'], v['Sut'],
                                 v['shear_yield_percent'], v['G'], v['E'], v['end_type'],
                                 v['spring_rate'], v['set_removed'], v['shot_peened'])
    nf_f, nl_f, N, Sf = s.fatigue_analysis(v['max_force'], v['Fmin'], v['reliability'],
                                           v['criterion'])
    buckles, safe_L = s.buckling(v['anchors'])
    return [['Spring index C', s.spring_index], ['Active coils Na', s.active_coils],
            ['Solid length Ls', s.solid_length], ['Free length L0', s.free_length],
            ['Pitch', s.pitch], ['Max shear stress', s.max_shear_stress],
            ['Static safety factor', s.static_analysis()],
            ['Static safety factor at solid', s.static_analysis(solid=True)],
            ['Fatigue safety factor nf', nf_f], ['First-cycle safety factor nl', nl_f],
            ['Cycles to failure', N], ['Buckles?', buckles], ['Max free length (no buckling)', safe_L],
            ['Design checks pass', s.check_design()]]


@calculator('Springs', 'Extension spring', [
    num('max_force', 'Max load Fmax', 60, 'N'), num('min_force', 'Min load Fmin', 20, 'N'),
    num('initial_tension', 'Initial tension', 5, 'N'), num('wire_diameter', 'Wire diameter d', 1.5, 'mm'),
    num('spring_diameter', 'Mean diameter D', 12, 'mm'), num('hook_r1', 'Hook radius r1', 6, 'mm'),
    num('hook_r2', 'Hook radius r2', 6, 'mm'), num('Sut', 'Ultimate strength Sut', 1600, 'MPa'),
    num('body_yield', 'Body shear yield (%)', 45, '%'), num('hook_normal_yield', 'Hook normal yield (%)', 75, '%'),
    num('hook_shear_yield', 'Hook shear yield (%)', 45, '%'), num('G', 'Shear modulus G', 79300, 'MPa'),
    num('E', 'Elastic modulus E', 203000, 'MPa'), num('spring_rate', 'Spring rate k', 2, 'N/mm'),
    num('reliability', 'Reliability', 90, '%'), choice('criterion', 'Fatigue criterion', 'gerber', FAIL_CRITERIA),
    flag('shot_peened', 'Shot peened')])
def extension_spring(v):
    s = ExtensionSpring(v['max_force'], v['initial_tension'], v['wire_diameter'], v['spring_diameter'],
                        v['hook_r1'], v['hook_r2'], v['Sut'], v['body_yield'], v['hook_normal_yield'],
                        v['hook_shear_yield'], v['G'], v['E'], v['spring_rate'], v['shot_peened'])
    fat = s.fatigue_analysis(v['max_force'], v['min_force'], v['reliability'], v['criterion'])
    return [['Free length L0', s.free_length], ['Body coils', s.body_coils], ['Max body shear stress', s.max_body_shear_stress],
            ['Max hook normal stress', s.max_hook_normal_stress],
            ['Max hook shear stress', s.max_hook_shear_stress],
            ['Static safety factor', s.static_analysis()], ['Fatigue result', fat],
            ['Design checks pass', s.check_design()]]


@calculator('Springs', 'Helical torsion spring', [
    num('max_moment', 'Max moment M', 800, 'N·mm'), num('wire_diameter', 'Wire diameter d', 2, 'mm'),
    num('spring_diameter', 'Mean diameter D', 16, 'mm'), num('leg1', 'Leg 1 length', 25, 'mm'),
    num('leg2', 'Leg 2 length', 25, 'mm'), num('Sut', 'Ultimate strength Sut', 2000, 'MPa'),
    num('yield_percent', 'Yield (% of Sut)', 78, '%'), num('G', 'Shear modulus G', 79300, 'MPa'),
    num('E', 'Elastic modulus E', 203000, 'MPa'), num('spring_rate', 'Spring rate k (N·mm/rad)', 2000, 'N·mm/rad'), num('density', 'Material density', 7850, 'kg/m³'),
    num('arbor_diameter', 'Arbor diameter', 8, 'mm'),
    num('min_moment', 'Min moment', 200, 'N·mm'), num('fatigue_percent', 'Fatigue strength (% of Sut)', 60, '%'),
    num('reliability', 'Reliability', 90, '%'), choice('criterion', 'Fatigue criterion', 'gerber', FAIL_CRITERIA),
    flag('shot_peened', 'Shot peened')])
def torsion_spring(v):
    s = HelicalTorsionSpring(v['max_moment'], v['wire_diameter'], v['spring_diameter'], v['leg1'],
                             v['leg2'], v['Sut'], v['yield_percent'], v['G'], v['E'], v['spring_rate'],
                             v['arbor_diameter'], v['shot_peened'], v['density'])
    fat = s.fatigue_analysis(v['max_moment'], v['min_moment'], v['fatigue_percent'],
                             v['reliability'], v['criterion'])
    return [['Loaded diameter', s.loaded_diameter], ['Clearance', s.clearance],
            ['Free length', s.free_length], ['Active coils', s.active_coils],
            ['Max stress', s.max_stress], ['Max angular deflection', s.max_angular_deflection],
            ['Weight', s.weight],
            ['Static safety factor', s.static_analysis()], ['Fatigue result', fat],
            ['Design checks pass', s.check_design()]]


def run(calc_id, raw_values):
    """Convert form values to Python types and run one calculator. Returns result pairs."""
    spec = CALCULATORS[calc_id]
    values = {}
    for field in spec['inputs']:
        raw = raw_values.get(field['name'], field['default'])
        if field['type'] == 'json':
            values[field['name']] = json.loads(raw) if isinstance(raw, str) else raw
        elif field['type'] == 'number':
            values[field['name']] = float(raw)
        else:
            values[field['name']] = raw
    return spec['run'](values)


def spec_list():
    """The calculators as plain JSON for the page (no functions)."""
    return [{k: c[k] for k in ('id', 'domain', 'title', 'inputs')} for c in CALCULATORS.values()]
