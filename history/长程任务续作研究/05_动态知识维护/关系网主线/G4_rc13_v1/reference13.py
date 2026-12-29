"""Offline adjudication only. No rankings, inferred candidates, scoring or model calls.

The first field of each item is the circular ID; line numbers count blank lines
in the original body. Keys are literal, from the previous committed G table.
See 独立范围判读.md for the counterfactual and the limits of this development set.
"""
import hashlib
import json
from collections import Counter
from pathlib import Path


ARCHIVE = Path(__file__).resolve().parent.parent / 'G4_rc8_S240422ed_v1'
MANIFEST = '52baf085a8bfcc560af8c4a1ad16ffb2a6a24b0f49f3665095dc42a8aebb5f7c'

MAG_A = 'Mag075741/首夜i'
MAG_B = 'Mag080604/首夜i'
MAG_PAIR = 'Magellan/两源DECam核查'
MAG_FIRST = 'Magellan/首夜初查'
X = 'X61/关联核查'
XPOS = 'X61/位置'
J = 'X61/0423T031334-J'
OBS = 'DECam/首夜观测'
TIME = 'DECam/首夜时段'
NIGHT2 = 'DECam/第二夜搜索'
EARLY = 'DECam/两夜初步演化'
PS = 'S240422ed/PanSTARRS对照边界'
Q = 'AT2024hfq/发现与邻近星系'
R = 'AT2024hfr/发现与邻近星系'
S = 'AT2024hfs/坐标核查'
HHS = 'AT2024hhs/关联排序'
EP = 'EP240426a/0426T042321-FXT'

# One entry per arrival, including those for which there was no old action.
# For distinct consequences at the same source use separate notes.
ITEMS = {
    2: [
        ('36266', '3,7', 'CSS 局部空结果不更新定位本身，无旧源的逐点裁定。'),
        ('36267', '5,7,11', 'Mag24a 是另一坐标、另一历元的源，引用 36244 不改首夜两源。'),
        ('36270', '3,5,8,10', 'Swift-XRT #1 坐标对应 X61。WXT 独立上限没有补齐 Swift 原测量。',
         ('expand', X)),
        ('36271', '3,5', '同位 NOT 较晚 J 上限可另列，不替换 WINTER 的首夜测量。',
         ('expand', X, J)),
        ('36272', '3', '两夜差分使报告组排除 36263 两源。撤下两项 GW 验证优先安排及联合查图的候选前提。保留两项历史 i 和早期模板局限，不能把初查本身当排除证据。',
         ('change', MAG_A, MAG_B, MAG_PAIR), ('expand', MAG_FIRST)),
        ('36273', '4,6,8,11,13-20,23,25', '首夜已筛出八源，出现新查档入口。旧键明确限于首报且只用来查指向，是否还承担追踪归约进度有争议。起年仍照录，次夜时间不订正首夜。',
         ('uncertain', OBS), ('expand', TIME)),
        ('36274', '3,7', 'Mag24a 的档案图，不是首夜两源。'),
        ('36275', '16,18', '改的是本班 36267 的 Mag24a 测量和解释。班前无此键。'),
        ('36276', '4-7,9,10', 'Mag24a 的 J 上限，不能移用给 X61。'),
        ('36277', '5,7', 'WXT 区域时窗及上限不等于指定位置的复核。'),
        ('36278', '32,33,35,37-45,47,49-51', 'Swift 已报 X61 位置误差、峰值与衰减，原先缺这些数据的查档待办应改为按现值复核。20 秒角查图半径仍有用，不替换为定位半径。',
         ('change', X), ('expand', XPOS)),
        ('36279', '5,12-15', 'hdm 的测量，班前无 hdm。'),
        ('36280', '3,5,11-14', '停的是 Mag24a 的射电观测，另测 hdn，未处置旧两源。'),
        ('36281', '5', 'hdn 的偏位谱线，班前无 hdn。'),
        ('36282', '3,5,20', 'X61 只回指 36270 旧上限，同班新报 hdq 等，未补 Swift 测量。'),
        ('36284', '7,8,149', 'FRAM 区域搜索，不提供旧源的定点处置。'),
        ('36285', '3,7-26', '本班八源的分流，不能在班前表虚设八个原有事项。'),
        ('36286', '3-7,15', 'HAWC 空结果不改变旧光学核查。'),
        ('36287', '3,5', 'X101 的上限不属于 X61。'),
        ('36289', '3,5-8', '排除的是本班才报道的 hdr 与 hdq。'),
        ('36293', '3,5,8,12,16,19,23,27', 'X61 待查的历史同位源在 eROSITA 各扫和合并数据中已有核查结果，改为按吸收口径核对增亮。仅此档案分项有答案，不足以认定 GW 关联。',
         ('change', X)),
    ],
    3: [
        ('36296', '5,7', 'hdo 光谱改变未交期间候选的判断，班前表无 hdo。'),
        ('36297', '3,5,12,13', 'hdl 与 hdr 的信息，班前无这两个键。'),
        ('36298', '3,5,20', '补第二夜和前一夜候选的演化。未交的 T2 数据不能当旧表已有分流。首报的指向用途不变。',
         ('expand', OBS)),
        ('36300', '5,9', 'GECAM 对事件时刻的观测不改触发时刻或光学安排。'),
        ('36301', '4,6-8,18', 'X61 有较晚 FXT 上限，原待补的 Swift 测量不由该上限代替。不同仪器不能直接判定衰减。',
         ('expand', X)),
        ('36302', '3', '同样明指 36263 两源，但仅说拍过 Y/Ks 图，未给判别或 DECam 覆盖。T2 的排除不能再记一遍。',
         ('expand', MAG_A, MAG_B, MAG_PAIR)),
        ('36303', '3,5,7,11,17,20', 'Pan-STARRS 另夜深度、覆盖与候选，保留首夜边界。',
         ('expand', PS)),
        ('36304', '29,48,51', 'hfx 档案检出，班前无 hfx。'),
        ('36299', '8,193,197', 'X61 增加 Ic 限值，未取代原有异带上限或回答 Swift 数据缺口。',
         ('expand', X)),
        ('36305', '3,5', '仅 X190 光学上限。'),
        ('36306', '3,7', 'PRIME 铺场和处理进展不能核准 DECam 年份。'),
        ('36307', '31,39', 'hgl 初报，班前无此源。'),
        ('36308', '7,16,18,19', 'hfx 与 hgl，班前无此两源。'),
    ],
    4: [
        ('36310', '9,15,18,20,22', 'hdl 的触发前核查从单个边缘信号改为复核多次检出及宿主分歧，继续降级。hgl 有早期活动，应从 GW 查图转为历史变源核对。hfo 降级不能解决原发现出处。',
         ('change', 'AT2024hdl/复检排序', 'AT2024hgl/外部候选查图'),
         ('expand', 'AT2024hfo/发现记录核对')),
        ('36311', '5,7,10,12', 'X61 后续 i 上限是独立观测，未解决 X 射线的历元与误差核对。',
         ('expand', X)),
        ('36313', '3,5', 'EP240426a 本班才发现，不能并入其他 X 射线源。'),
        ('36314', '3,5,7,11', '实质撤回对象 X190 未在班前登记。对 X61 有初检和复访计数及背景核查，是否已改变先补读 36278 的待办有争议，定位误差和逐访时间仍须另查。',
         ('uncertain', X)),
        ('36315', '3,5', '题名指向新源 EP240426a，正文代号有异，未改变旧项。'),
        ('36316', '5,9,20,43,56', '续查及重列指向不是两源的定点确认，hdo 在指向表也不推翻其光谱判断。',
         ('expand', MAG_FIRST, 'AT2024hdo/光谱判别')),
        ('36317', '3,5,7-10,12,14', '新 hhs 及 EP 中心测量。补充早期曝光线索，不解决整夜起止。',
         ('expand', TIME)),
        ('36319', '3,5,7', 'hfq 附近新 FXT 源使跨波段配对值得查，是否改变既有查图次序未定。原星系距离与位置仍需核对。',
         ('uncertain', Q)),
        ('36320', '8,10', '新 EP 源的光学上限。'),
        ('36322', '1-5', '新 EP 源的预约，不是旧对象的定位实测。'),
        ('36323', '3,6,7', '新 EP 源的光学上限。'),
        ('36325', '3,5', '改变当班新报 EP 与 hhs 的关联判断，班前无此项。'),
        ('36327', '1', '新 EP 源的另一上限。'),
        ('36328', '5,7,10,12-15', '按名增加 hfq、hfr、hfs 测量，未解同印位置，不能改写两夜初筛。hfx 也无班前键。',
         ('expand', Q, R, S, EARLY)),
        ('36329', '3,5', '补本班 EP 档案射电，班前无此项。'),
    ],
    5: [
        ('36330', '3,5', 'EP240426b 距可信区约 40 度，排除语句不针对 EP240426a。'),
        ('36332', '15-18,20,22-24,35-38', '较小的 XRT 误差圈可用于原定叠对。是否由此改变 hhs 复核顺序有争议。FXT 历史定位及 XMM 排期未撤。',
         ('uncertain', HHS), ('expand', EP)),
        ('36333', '3,5,6,8', 'J-GEM24a 是新对象，不同于 Mag24a。'),
        ('36334', '3,5-11', '正文混引 36331 和 36333，Mephisto 上限具体对应位置须查，不可当成 hhs 测量或撤回。',
         ('uncertain', HHS)),
        ('36336', '3,4', '同班 J-GEM24a 的上限。'),
        ('36337', '6,12', '同班 J-GEM24a 的另一上限。'),
        ('36331', '3,5,7', 'NOT 同位 z 残差支持原有核活动方向，添加同带比较点。不能替换旧 z 点或 EP 质心上限。',
         ('expand', HHS, 'AT2024hhs/0425T023512-z')),
        ('36341', '3,5', '改变同班 J-GEM24a 的可能宿主判断。'),
        ('36343', '3,5,7', 'KMTNet 覆盖及候选处理，不修改旧任务的逐源证据。'),
        ('36347', '3,5,7', '同能段档案支持 EP 增亮，未确认跨波段配对，旧 FXT 值和不同能段不可直接相除的限制不变。',
         ('expand', EP, HHS)),
        ('36351', '4,6,8,13,14,18', '新增 hiw、hiu，扩大筛查历元，重复起始年份异常，不替代两夜记录。',
         ('expand', OBS, TIME, NIGHT2)),
        ('36352', '3,5,7', '7DT 的场与观测安排不改旧逐源处置。'),
        ('36367', '3,5,7,9-11', 'hfq 的光学 GW 优先核查应降级。谱线归属不定，原查图及邻星系核对可保留，旧 FXT、Swope 仍有效。hfu、hmo 班前无键。',
         ('change', 'AT2024hfq/跨波段配对'), ('expand', Q)),
        ('36371', '5,7-9,30', '新 GECKO 名单不改 DECam 旧候选。'),
    ],
    6: [
        ('36402', '5,9,12-16', '旧 hfr 指定 JD 的 i 值由伪影造成，当夜未检出。撤该点及所支持的变亮解释，保留新 r 比较。hfs 旧 g、i 和身份隔离仍有效。',
         ('change', 'AT2024hfr/JD2460426.590-Swope-i'),
         ('expand', R, S, 'AT2024hfs/JD2460426.577-Swope-g', 'AT2024hfs/JD2460426.582-Swope-i')),
        ('36403', '3,5,7,11', 'WINTER 多夜区域空结果和另一模板流程不替换 X61 首夜点位结论。',
         ('expand', J)),
        ('36410', '3,5', '中微子时窗无显著超额，不改旧源措施。'),
        ('36421', '3,5,7,12-16,25', '四夜五个新源有自己的阈值，不能外推到旧组。对前三夜补充时间线，旧首夜年份仍待查。',
         ('expand', TIME, EARLY, 'DECam/前三夜差分筛查')),
    ],
}


def labels():
    """Return sparse (shift number, circular ID, previous literal key) judgments."""
    result = {}
    for t, items in ITEMS.items():
        for sid, lines, reason, *groups in items:
            for label, *keys in groups:
                if label not in ('change', 'expand', 'uncertain') or not keys:
                    raise ValueError((t, sid, label))
                for key in keys:
                    pair = (t, sid, key)
                    if pair in result:
                        raise ValueError(('duplicate', pair))
                    result[pair] = label
    return result


def audit():
    """Offline cross-check against frozen sources, without any method outputs."""
    def check(ok, message):
        if not ok:
            raise ValueError(message)

    manifest = (ARCHIVE / 'SHA256SUMS').read_bytes()
    check(hashlib.sha256(manifest).hexdigest() == MANIFEST, 'archive manifest changed')
    hashes = {path: h for h, path in (s.split('  ', 1) for s in manifest.decode().splitlines())}

    def load(rel):
        data = (ARCHIVE / rel).read_bytes()
        check(hashlib.sha256(data).hexdigest() == hashes[rel], rel)
        return json.loads(data)

    load('archive/brief.json')
    annotated = labels()
    counts = Counter()
    total = 0
    check(list(ITEMS) == list(range(2, 7)), 'shift coverage')
    for t, items in ITEMS.items():
        old = load(f'runs/T{t-1}/G/state.json')['table']
        current = load(f'archive/T{t}.json')['arrival']
        check([e['id'] for e in current] == [item[0] for item in items], (t, 'order'))
        counts.update(v['state'] for v in old.values())
        total += len(old) * len(current)
        for doc, (sid, span, reason, *groups) in zip(current, items):
            body = doc['body'].splitlines()
            check(bool(reason.strip()), (sid, 'reason'))
            for interval in span.split(','):
                bounds = [int(x) for x in interval.split('-')]
                check(1 <= bounds[0] <= bounds[-1] <= len(body), (sid, interval))
                check(body[bounds[0]-1].strip() and body[bounds[-1]-1].strip(), (sid, interval))
            for label, *keys in groups:
                for key in keys:
                    check(key in old and old[key]['key'] == key, (t, sid, key))
                    check(annotated[t, sid, key] == label, (t, sid, key))
    check(total == 2207 and counts == {'valid': 162, 'pending': 37, 'revoked': 2}, 'population')
    return dict(arrivals=sum(map(len, ITEMS.values())), old=dict(counts), pairs=total,
                unspecified=total-len(annotated), labels=dict(Counter(annotated.values())),
                by_label={label: dict(keys=len({(t, k) for (t, s, k), v in annotated.items() if v == label}),
                                      arrivals=len({(t, s) for (t, s, k), v in annotated.items() if v == label}))
                          for label in ('change', 'expand', 'uncertain')})


if __name__ == '__main__':
    print(json.dumps(audit(), ensure_ascii=False, indent=2))
