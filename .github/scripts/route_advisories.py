"""Bounded, offline observations for generated rule sets. No policy decisions."""
from __future__ import annotations

import ipaddress
import re
from collections import defaultdict


PROXY = 'Rule/NonCN.list'
DIRECT = ('Rule/China.list', 'Rule/CN-Additional.list', 'Rule/Novel.list')
# Examples, not an exhaustive provider inventory or a list of forbidden domains.
SHARED = frozenset('''amazonaws.com cloudfront.net akamaized.net akamaihd.net akadns.net
azureedge.net windows.net cloudflare.com fastly.net workers.dev pages.dev github.io
vercel.app googleapis.com googleusercontent.com firebaseio.com appspot.com aliyuncs.com
myqcloud.com sentry.io stripe.com auth0.com onetrust.com cookielaw.org braze.com
optimizely.com intercom.io'''.split())


def domains(rules):
    exact, suffix = set(), set()
    for rule in rules:
        kind, value, *_ = rule.split(',')
        if kind == 'DOMAIN':
            exact.add(value)
        elif kind == 'DOMAIN-SUFFIX':
            suffix.add(value)
    return exact, suffix


def covers(index, value, subtree):
    exact, suffix = index
    if not subtree and value in exact:
        return True
    labels = value.split('.')
    return any('.'.join(labels[i:]) in suffix for i in range(len(labels)))


def intersection(left, right):
    # For two suffixes, only the more specific one can describe their overlap.
    exact, suffix = set(), set()
    for source, target in ((left, right), (right, left)):
        exact.update(h for h in source[0] if covers(target, h, False))
        suffix.update(h for h in source[1] if covers(target, h, True))
    return exact, suffix


def breadth(rule):
    kind, value, *_ = rule.split(',')
    if kind == 'DOMAIN-SUFFIX' and (value in SHARED or '.' not in value):
        return 'shared/TLD suffix'
    if kind in {'IP-CIDR', 'IP-CIDR6'}:
        network = ipaddress.ip_network(value)
        if network.prefixlen <= (17 if network.version == 4 else 32):
            return 'large prefix'
    if kind in {'IP-ASN', 'DOMAIN-KEYWORD', 'DOMAIN-WILDCARD'}:
        return kind
    return None


def route_advisories(previous, current):
    lines = ['Route delta vs previous (advisory only; static lists, not device routing)']
    groups = defaultdict(set)
    missing = sorted({PROXY, *DIRECT} - (previous.keys() & current.keys()))
    if missing:
        lines.append('  Incomplete domain comparison: ' + ', '.join(missing))
    elif any(previous[p] != current[p] for p in (PROXY, *DIRECT)):
        old_proxy, new_proxy = domains(previous[PROXY]), domains(current[PROXY])
        for path in DIRECT:
            if old_proxy == new_proxy and previous[path] == current[path]:
                continue
            old_direct = domains(previous[path])
            old = intersection(old_proxy, old_direct)
            new = intersection(new_proxy, domains(current[path]))
            for subtree, entries in enumerate(new):
                for host in entries:
                    if covers(old, host, subtree):
                        continue
                    changed = [label for label, index in (('NonCN', old_proxy), ('DIRECT', old_direct))
                               if not covers(index, host, subtree)]
                    label = f'NonCN vs {path} (expanded: {"+".join(changed)})'
                    groups[label].add(('suffix ' if subtree else 'exact ') + host)
    for path in current.keys() & previous.keys():
        for rule in current[path] - previous[path]:
            category = breadth(rule)
            if category:
                groups[f'{path}: added {category}'].add(rule.split(',')[1])
    if not groups and not missing:
        lines.append('  No new monitored overlaps or flagged additions')
    for label in sorted(groups)[:40]:
        entries = groups[label]
        examples = '; '.join(sorted(entries)[:5])
        safe = re.sub(r'[^a-zA-Z0-9.,:; /_+*()\-]', '?', f'{label}: {len(entries)}; samples: {examples}')
        lines.append('  Advisory: ' + safe[:480])
    if len(groups) > 40:
        lines.append(f'  {len(groups) - 40} additional groups omitted')
    return lines
