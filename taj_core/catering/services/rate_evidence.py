import math


def recommend(records):
    result = dict(season_count=len(records), recommended_rate=None, confidence='Insufficient', reason='')
    if not records or len({r['season'] for r in records}) != len(records):
        result['reason'] = 'Missing or duplicate season evidence'
        return result
    total = exposure = 0.0
    for r in records:
        n, issued, returned = (float(r[k] or 0) for k in ('exposures','issued_qty','returned_qty'))
        if not r['returns_complete'] or r['shortage_status'] != 'No Shortage' or not all(map(math.isfinite, (n, issued, returned))) or n <= 0 or issued <= 0 or not 0 <= returned <= issued:
            result['reason'] = 'Incomplete returns, shortage risk or invalid evidence'
            return result
        weight = 0.5 if r['approximate'] else 1.0
        total += weight * (issued - returned)
        exposure += weight * n
    result.update(recommended_rate=total / exposure, confidence='Low' if len(records) == 1 or any(r['approximate'] for r in records) else 'Moderate', reason='Exposure-weighted estimated net usage; review before approval')
    return result
