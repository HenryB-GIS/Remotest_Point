"""Check the frozen Styria evidence without downloading regional road extracts."""
import hashlib
import json
import math
from pathlib import Path
import unittest

from analysis.roads import SCENARIOS


ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / 'results'


class PublishedResults(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = (RESULTS / 'styria-2026-11-01.json').read_bytes()
        cls.digest = hashlib.sha256(raw).hexdigest()
        run = json.loads(raw)
        cls.inputs = run['inputs']
        cls.winners = run['winners']
        cls.comparison = json.loads((RESULTS / 'styria-comparison.json').read_bytes())
        cls.change = json.loads((RESULTS / 'styria-one-track.json').read_bytes())
        cls.track = json.loads((RESULTS / 'styria-track-crosscheck.json').read_bytes())

    def test_map_and_comparison_use_the_same_discovery(self):
        script = (ROOT / 'docs/styria-data.js').read_text(encoding='utf-8').strip()
        atlas = json.loads(script.removeprefix('const atlas = ').removesuffix(';'))
        for record in [atlas, self.comparison, self.change]:
            self.assertEqual(record['discovery_sha256'], self.digest)
        self.assertEqual(set(atlas['winners']), set(SCENARIOS))
        for key in SCENARIOS:
            winner = self.winners[key]
            mapped = atlas['winners'][key]
            for field in ('lonlat', 'way_id', 'distance_m', 'upper_bound_m'):
                self.assertEqual(mapped[field], winner[field])
            comparison = self.comparison['scenarios'][key]
            self.assertEqual(mapped['reference'], comparison)
            self.assertAlmostEqual(comparison['winner_advantage_m'],
                                   winner['distance_m'] - comparison['distance_m'])

    def test_bounds_and_nested_distances(self):
        ordered = [self.winners[k] for k in SCENARIOS]
        for key, winner in zip(SCENARIOS, ordered):
            distance = winner['distance_m']
            self.assertEqual(winner['scores_m'][key], distance)
            gap = winner['upper_bound_m'] - distance
            self.assertTrue(0 <= gap <= self.inputs['tolerance_m'])
            self.assertLess(winner['upper_bound_m'], self.inputs['road_buffer_m'])
            scores = [winner['scores_m'][k] for k in SCENARIOS]
            self.assertEqual(scores, sorted(scores, reverse=True))
            for scenario, score in winner['scores_m'].items():
                self.assertLessEqual(score, self.winners[scenario]['upper_bound_m'])
        for fewer, more in zip(ordered, ordered[1:]):
            self.assertLessEqual(fewer['road_count'], more['road_count'])
            self.assertLessEqual(more['distance_m'], fewer['upper_bound_m'])

    def test_single_track_changes_are_distinct_from_the_broad_policy(self):
        b, c = self.winners['B'], self.winners['C']
        plus = self.change['cases']['B_plus_way']
        minus = self.change['cases']['C_minus_way']
        self.assertEqual(plus['road_count'], b['road_count'] + 1)
        self.assertEqual(minus['road_count'], c['road_count'] - 1)
        for case in (plus, minus):
            for key, expected in case['pin_separation_m'].items():
                self.assertAlmostEqual(math.dist(case['xy'], self.winners[key]['xy']), expected)
        self.assertEqual(round(math.dist(b['xy'], c['xy'])), 336)
        self.assertEqual(round(math.dist(b['xy'], plus['xy'])), 11407)

    def test_reference_tile_matches_the_documented_crosscheck(self):
        tile = ROOT / 'verification/basemap-at/basemap-14-5717-8832.pbf'
        self.assertEqual(hashlib.sha256(tile.read_bytes()).hexdigest(),
                         self.track['tile_sha256_decoded'])
        self.assertEqual(self.track['way_id'], self.change['way_id'])
        self.assertEqual(self.track['metric_crs'], self.inputs['metric_crs'])
