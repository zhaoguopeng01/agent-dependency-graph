STATES={'on','off','unknown','conflict','outside'}
def fuse(xs,op):
    if not xs or not set(xs)<=STATES:raise ValueError('empty group or invalid signal')
    if op=='all':
        if 'outside' in xs:return 'outside'
        if 'off' in xs:return 'off'
        if 'conflict' in xs:return 'conflict'
        if 'unknown' in xs:return 'unknown'
        return 'on'
    if op!='any':raise ValueError('bad operation')
    # A contradiction on an applicable alternative is not a clean negative.
    if 'conflict' in xs:return 'conflict'
    if 'on' in xs:return 'on'
    if 'unknown' in xs:return 'unknown'
    if 'off' in xs:return 'off'
    return 'outside'
