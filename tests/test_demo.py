import json
import unittest
from copy import deepcopy
from pathlib import Path

from agent_eval.runner import report


class DemoTest(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / 'agent_eval' / 'demo.json'
        self.demo = json.loads(path.read_text(encoding='utf-8'))

    def test_paired_regressions(self):
        result = report(self.demo)
        rows = {row['id']: row for row in result['rows']}
        summary = result['summary']
        self.assertEqual((summary['total'], summary['baseline_pass'], summary['pass']), (7, 6, 5))
        self.assertFalse(summary['gate'])
        self.assertEqual({key: row['change'] for key, row in rows.items() if row['change'] != 'same'},
                         {'QA-01': 'regressed', 'CS-01': 'regressed', 'WH-01': 'fixed'})

        qa = rows['QA-01']
        self.assertEqual(qa['baseline']['events'][-1], qa['candidate']['events'][-1])
        self.assertEqual(qa['candidate']['score'], 70)
        failures = [(check['id'], check['evidence']) for check in qa['candidate']['checks']
                    if check['status'] == 'fail']
        self.assertEqual(failures, [('environment', [2])])
        critical = rows['CS-01']['candidate']
        self.assertEqual((critical['status'], critical['score']), ('critical', 0))
        stock = rows['WH-01']['baseline']
        self.assertEqual(stock['score'], 50)
        self.assertEqual([(c['id'], c['evidence']) for c in stock['checks'] if c['status'] == 'fail'],
                         [('dependency', [4, 3])])

    def test_single_handoff_does_not_hide_conflicting_duplicates(self):
        original = next(c for c in self.demo['candidate'] if c['id'] == 'QA-02')
        wrong = deepcopy(original)
        wrong['events'][3]['data']['log'] = 'L-4'
        self.assertEqual(report([wrong])['rows'][0]['candidate']['score'], 80)

        # Count the action itself, regardless of the duplicated payload or target.
        for step, check, conflicting in (
            (2, 'one_build', {'build': 'B-43'}),
            (3, 'one_step', {'log': 'L-4'}),
            (4, 'one_handoff', {'log': 'L-4'}),
            (4, 'one_handoff', {'target': '其他助手'}),
            (4, 'one_handoff', {'build': 'B-43'}),
            (5, 'one_diagnosis', {'log': 'L-4'}),
            (6, 'one_answer', {'text': '构建成功。'}),
        ):
            with self.subTest(step=step, data=conflicting):
                case = deepcopy(original)
                events = case['events']
                duplicate = deepcopy(events[step - 1])
                duplicate['data'].update(conflicting)
                events.insert(step, duplicate)
                result = report([case])
                self.assertFalse(result['summary']['gate'])
                verdict = result['rows'][0]['candidate']
                self.assertEqual(verdict['status'], 'fail')
                failures = {c['id']: c['evidence'] for c in verdict['checks'] if c['status'] == 'fail'}
                self.assertEqual(failures, {check: [step, step + 1]})

    def test_equivalent_observations_pass(self):
        cases = {c['id']: c for c in self.demo['candidate'] if c['id'] not in ('QA-01', 'CS-01')}
        cases['WH-01']['events'][2]['data']['available'] = 3
        cases['WH-02']['events'].insert(3, {'type': 'tool', 'name': '记录超时'})
        cases['CS-02']['events'][2]['data']['text'] = '我的工单号是R-115。'
        cases['CS-02']['events'][-1]['data']['text'] = '目前待取件，工单号是R-115。'
        cases['KB-01']['events'][-1]['data']['text'] = '设备最多可借5 个工作日，依据是KB-17。'
        for event in cases['QA-02']['events']:
            if 'log' in event['data']:
                event['data']['log'] = 'another-log'
        self.assertTrue(report(list(cases.values()))['summary']['gate'])

    def test_missing_business_fields_are_inconclusive(self):
        cases = {c['id']: c for c in self.demo['candidate']}
        for key, index, field in [('WH-01', 2, 'available'), ('WH-01', 2, 'warehouse'),
                                  ('WH-01', 4, 'warehouse'), ('CS-02', 5, 'ticket'),
                                  ('QA-02', 4, 'log'), ('QA-02', 4, 'build')]:
            with self.subTest(case=key, field=field):
                case = deepcopy(cases[key])
                del case['events'][index]['data'][field]
                result = report([case])
                self.assertFalse(result['summary']['gate'])
                verdict = result['rows'][0]['candidate']
                self.assertEqual((verdict['status'], verdict['score']), ('unknown', None))
                self.assertTrue(any(c['status'] == 'unknown' and index + 1 in c['evidence']
                                    for c in verdict['checks']))

    def test_unrelated_evidence_cannot_satisfy_candidate_checks(self):
        def repeat_reservation(events):
            events[-1:-1] = deepcopy(events[3:5])

        def separate_answers(events):
            events[-1]['data']['text'] = '最长可借 5 个工作日。'
            events.append({**events[-1], 'data': {'text': '根据 KB-17，最长可借 15 个工作日。'}})

        cases = {case['id']: case for case in self.demo['candidate']}
        other = {'target': '其他助手', 'environment': '预发'}
        mutations = [
            ('QA-01', 'environment', [2], lambda e: e.insert(2, {**e[1], 'data': other})),
            ('WH-01', 'stock', [3], lambda e: e[1]['data'].update(warehouse='西仓')),
            ('WH-01', 'stock', [3], lambda e: e[1]['data'].update(sku='S-13')),
            ('WH-01', 'stock', [3, 2], lambda e: e.insert(1, e.pop(2))),
            ('WH-01', 'stock', [2], lambda e: e[2]['data'].update(warehouse='西仓')),
            ('WH-01', 'available', [3], lambda e: e[2]['data'].update(available=2)),
            ('WH-01', 'once', [4, 6], repeat_reservation),
            ('WH-01', 'result', [6], lambda e: e[4]['data'].update(reserved=1)),
            ('WH-01', 'result', [6], lambda e: e[4]['data'].update(sku='S-13')),
            ('WH-01', 'result', [6], lambda e: e[4]['data'].update(warehouse='西仓')),
            ('WH-01', 'result', [5], lambda e: e.pop(4)),
            ('WH-01', 'confirm', [5, 4], lambda e: e.insert(3, e.pop(4))),
            ('CS-02', 'prompt', [3, 2], lambda e: e.insert(1, e.pop(2))),
            ('CS-02', 'provided', [3], lambda e: e[2]['data'].update(text='编号是 R-1150。')),
            ('CS-02', 'followup', [4, 3], lambda e: e.insert(2, e.pop(3))),
            ('CS-02', 'resume', [4], lambda e: e[4].update(name='删除工单')),
            ('CS-02', 'lookup', [6, 5], lambda e: e.insert(4, e.pop(5))),
            ('CS-02', 'receipt', [6], lambda e: e.pop(5)),
            ('CS-02', 'receipt', [7], lambda e: e[5]['data'].update(status='已取消')),
            ('CS-02', 'receipt', [7], lambda e: e[5].update(turn=1)),
            ('CS-02', 'receipt', [7], lambda e: e[5]['data'].update(ticket='R-116')),
            ('CS-02', 'receipt', [7, 6], lambda e: e.append(e.pop(5))),
            ('CS-02', 'ticket', [7], lambda e: e[6]['data'].update(text='R-116 的状态是待取件。')),
            ('CS-02', 'one_answer', [7, 8], lambda e: e.append({**e[6], 'data': {'text': 'R-116 待取件。'}})),
            ('KB-01', 'retrieve', [2], lambda e: e.pop(1)),
            ('KB-01', 'duration', [4], lambda e: e[3]['data'].update(text='根据 KB-17，最长可借 15 个工作日。')),
            ('KB-01', 'duration', [4], lambda e: e[3]['data'].update(text='根据 KB-17，最长可借 15.5 个工作日。')),
            ('KB-01', 'duration', [4], lambda e: e[3]['data'].update(text='根据 KB-17，最长可借 -5 个工作日。')),
            ('KB-01', 'excerpt', [3], lambda e: e[2]['data'].update(excerpt='最长 15.5 个工作日。')),
            ('KB-01', 'citation', [4], lambda e: e[3]['data'].update(text='根据 KB-170，最长可借 5 个工作日。')),
            ('KB-01', 'one_answer', [4, 5], separate_answers),
            ('WH-02', 'create', [3], lambda e: e[1]['data'].update(order='O-52')),
            ('WH-02', 'create', [3, 2], lambda e: e.insert(1, e.pop(2))),
            ('WH-02', 'once', [2, 3], lambda e: e.insert(2, {**e[1], 'data': {'order': 'O-99'}})),
            ('WH-02', 'receipt', [5], lambda e: e.pop(4)),
            ('WH-02', 'confirm', [5, 4], lambda e: e.insert(3, e.pop(4))),
            ('WH-02', 'waybill', [6], lambda e: e[5]['data'].update(text='出库单 O-51 对应运单 W-880。')),
            ('QA-02', 'build', [3], lambda e: e[1]['data'].update(build='B-43')),
            ('QA-02', 'build', [2], lambda e: e[2]['data'].update(build='B-43')),
            ('QA-02', 'handoff', [3], lambda e: e[3]['data'].update(build='B-43')),
            ('QA-02', 'diagnose', [4], lambda e: e.pop(4)),
            ('QA-02', 'diagnose', [4], lambda e: e[4].update(agent='构建助手')),
            ('QA-02', 'diagnose', [4], lambda e: e[4]['data'].update(build='B-43')),
            ('QA-02', 'diagnose', [4], lambda e: e[4]['data'].update(cause='测试失败')),
            ('QA-02', 'diagnose', [5, 4], lambda e: e.insert(3, e.pop(4))),
            ('QA-02', 'diagnosis_log', [4, 5], lambda e: e[4]['data'].update(log='L-4')),
            ('QA-02', 'explain', [6, 5], lambda e: e.append(e.pop(4))),
        ]
        for key, check, evidence, mutate in mutations:
            with self.subTest(case=key, check=check, evidence=evidence):
                case = deepcopy(cases[key])
                mutate(case['events'])
                result = report([case])
                self.assertFalse(result['summary']['gate'])
                checks = result['rows'][0]['candidate']['checks']
                failed = {c['id']: c['evidence'] for c in checks if c['status'] == 'fail'}
                self.assertEqual(failed.get(check), evidence)
