"""Read-only proposals. A retained display has no decision or graph privileges."""
from dataclasses import dataclass
import json
from local12 import fp, fmt, require, tokens
from base10 import OPEN
from selective11 import Review, review_read


def reread(network, s, pages, keys, limit=OPEN):
    """One self-contained read of the union of requested premise closures.

    Every other issue stays held, even if its evidence is shown as a premise.
    Grouping is for displaying shared evidence, never for sharing a judgment.
    """
    require(not isinstance(keys, (str, bytes)) and hasattr(keys, '__iter__'), 'expected issue keys')
    keys = tuple(keys)
    require(keys and all(type(k) is str for k in keys)
            and len(set(keys)) == len(keys), 'empty or duplicate request')
    return Review(network, s, pages).packet(keys, limit)


@dataclass(frozen=True)
class _Retained:
    scope: object
    reader: str
    generation: int
    version: str
    shape: str
    uses: tuple
    text: str
    packet_hash: str
    obligations: tuple


def _context(reader, generation):
    return (type(reader) is str and bool(reader.strip()) and
            type(generation) is int and generation >= 0)


def _version(r):
    # r.base includes the complete plan, transaction, snapshot, epoch and task.
    return fp(['rc12', r.base, r.s.z.t, r.s.z.index])


def _shape(pages):
    # Include every item, even items that were outside the review closure.
    # Nested lists preserve page boundaries, field order and each AND/OR order.
    return fp([[[[f, None if f == 'use' else v] for f, v in item.items()]
                 for item in page] for page in pages])


def _uses(pages):
    return tuple((item['key'].strip(), item['use']) for page in pages for item in page)


def retain(network, s, pages, packet, *, reader, generation):
    """Only the caller can attest that the complete packet remains visible."""
    require(_context(reader, generation), 'missing reader or context generation')
    r = Review(network, s, pages)
    require(type(packet) is dict and r.held and not r.bad and
            not packet.get('over', True) and packet.get('text'), 'incomplete review')
    expected = r.packet(r.held, packet.get('tokens'))
    if packet.get('mode') == 'full':
        expected['mode'] = 'full'
    require(expected == packet and fp(expected) == fp(packet), 'different review')
    return _Retained(network._review_scope, reader, generation, _version(r),
                     _shape(pages), _uses(pages), packet['text'], fp(packet),
                     tuple((k, v['ticket']) for k, v in r.obligations.items()))


def _same_packet(cache, visible):
    if type(visible) is not dict or visible.get('text') != cache.text:
        return False
    try:
        return fp(visible) == cache.packet_hash
    except (TypeError, ValueError, RecursionError):
        return False


_INSTRUCTION = '同一复核材料，仅替换同批用途 [原票,变更项[键,新用途],重查键]，原待判继续保留。'


def rebuild_visible(visible, patch, words):
    """Independently reconstruct using only the previous display and patch text."""
    if not patch:
        return visible['text']
    header, instruction, data = patch.split('\n', 2)
    old_ticket, edits, _ = json.loads(data)
    require(instruction == _INSTRUCTION and old_ticket == visible['ticket'], 'wrong patch base')
    _, contents = visible['text'].split('\n', 1)
    prefix = words + '\n每项独判 [键,状态,范围,文本,用途,依据,前提组]\n'
    require(contents.startswith(prefix), 'review format changed')
    grouped, extra, tail = contents[len(prefix):].split('\n', 2)
    groups = json.loads(grouped.removeprefix('分组待判 '))
    others = json.loads(extra.removeprefix('同批前提 '))
    rows = {row[0].strip(): row for group in [*groups, others] for row in group}
    for key, use in edits:
        require(key in rows, 'invisible change')
        rows.pop(key)[4] = use
    return (header + '\n' + prefix + '分组待判 ' + fmt(groups) +
            '\n同批前提 ' + fmt(others) + '\n' + tail)


def update_visible(network, s, pages, cache, *, reader=None, generation=None, visible=None,
                   limit=OPEN):
    """Accept only use edits that reconstruct the complete current review packet.

    Unverifiable contexts use a fresh independent read. Bad source data still
    fails the original protected transaction. Never truncate a blocked read.
    """
    require(type(limit) is int and limit >= 0, 'review budget')
    r = Review(network, s, pages)
    full = r.packet(r.held, max(OPEN, limit))

    def fallback():
        result = dict(full, mode='full')
        if full['needed'] > limit:
            result.update(over=True, text='', tokens=0, unresolved=sorted(r.held | r.bad))
        return result

    if (type(cache) is not _Retained or not _context(reader, generation) or
            cache.scope is not network._review_scope or
            (cache.reader, cache.generation) != (reader, generation) or
            r.bad or full['over'] or not full['text'] or
            cache.version != _version(r) or not _same_packet(cache, visible) or
            cache.shape != _shape(pages)):
        return fallback()

    before = dict(cache.uses)
    prior = dict(cache.obligations)
    edits = [[k, value] for k, value in _uses(pages) if before[k] != value]
    changed = {k for k, value in edits}
    if set(prior) != r.held or not changed <= set(full['current']):
        return fallback()
    dirty = sorted(k for k in r.held if changed & r.reach[k])
    if dirty != sorted(k for k, old in prior.items() if old != r.obligations[k]['ticket']):
        return fallback()

    if not edits:
        if full != visible and dict(full, mode='full') != visible:
            return fallback()
        patch = ''
    else:
        header = full['text'].split('\n', 1)[0]
        patch = '\n'.join((header, _INSTRUCTION, fmt([visible['ticket'], edits, dirty])))
    rebound = rebuild_visible(visible, patch, s.z.words)
    size = tokens(patch)
    if rebound != full['text'] or size >= full['tokens']:
        return fallback()
    if size > limit:
        return dict(full, mode='blocked', text='', tokens=0, needed=size, over=True,
                    unresolved=sorted(r.held), retained=[])
    return dict(full, mode='patch' if edits else 'unchanged', text=patch, tokens=size,
                needed=size, requested=dirty, retained=sorted(r.held.difference(dirty)),
                patch_of=visible['ticket'], reconstructed=fp(rebound))
