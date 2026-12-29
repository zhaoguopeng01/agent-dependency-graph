"""rc12 defaults to the frozen difference directory. No proposal-aware placement."""
from local12 import require
from base10 import OPEN
from binding10 import CheckedRouter
import selective12


class DirectoryRouter(CheckedRouter):
    def plan(self, z, g, cap=OPEN):
        # Desk.visible fingerprints the original records, but not the derived
        # index displayed even for omitted records. Check before any cache hit.
        require(len(z.new) == len(set(z.new)) and set(z.new) <= z.db.keys()
                and tuple(z.new) == z.s._new, 'arrival directory order')
        canonical = '\n'.join('[' + k + '] ' + z.db[k]['utc'][:16] + ' ' + z.db[k]['title']
                              for k in z.new)
        require(z.index == canonical, 'directory drift')
        return super().plan(z, g, cap)


class Layout12Mixin:
    """Compose in front of Network11. Keep its original and sharing controls."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.route = DirectoryRouter()
        # This marker is never serialized. A restart requires a new cold read.
        self._review_scope = object()

    def prepare(self, z, parts=1, *, mode='directory'):
        require(mode in ('original', 'directory', 'first', 'shared'), 'unknown placement')
        return super().prepare(z, parts, mode=mode)

    def review_read(self, s, pages, limit=OPEN):
        return selective12.review_read(self, s, pages, limit)

    def reread(self, s, pages, keys, limit=OPEN):
        return selective12.reread(self, s, pages, keys, limit)

    def retain(self, s, pages, packet, *, reader, generation):
        return selective12.retain(self, s, pages, packet, reader=reader, generation=generation)

    def update_visible(self, s, pages, cache, *, reader=None, generation=None,
                       visible=None, limit=OPEN):
        return selective12.update_visible(self, s, pages, cache, reader=reader,
                                          generation=generation, visible=visible, limit=limit)
