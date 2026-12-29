import re,json,sys,hashlib
from collections import defaultdict,Counter
from copy import deepcopy
def spans(s,pat):return [[m.start(),m.end(),m.group()] for m in re.finditer(pat,s,re.I)]
def anyof(p,t):return re.search(p,t,re.I) is not None
