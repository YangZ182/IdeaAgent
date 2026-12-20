import unittest
from pathlib import Path

from ideaagent.api.security import InvalidSharedToken, MissingSharedToken, validate_shared_token
from ideaagent.interaction.mobile import new_session, session_view, should_replace_session
from ideaagent.research.pipeline import emit_progress
from ideaagent.research.service import run_research_workflow


class Detector:
    last_result = {"activity": "still"}


class ModuleBoundaryTests(unittest.TestCase):
    def test_progress_is_explicit(self):
        events = []
        emit_progress(lambda phase, message: events.append((phase, message)), "running", "work")
        emit_progress(None, "running", "ignored")
        self.assertEqual(events, [("running", "work")])

    def test_shared_token_requires_configuration_and_exact_match(self):
        with self.assertRaises(MissingSharedToken):
            validate_shared_token(None, "")
        with self.assertRaises(InvalidSharedToken):
            validate_shared_token("secret", "wrong")
        validate_shared_token("secret", "secret")

    def test_mobile_session_helpers_keep_wire_shape(self):
        session = new_session("meeting", "batch", 10.0, Detector)
        view = session_view(session)
        self.assertEqual(view["result"], "meeting")
        self.assertEqual(view["last_seq"], -1)
        self.assertEqual(view["clarification_batch_id"], "batch")
        self.assertIsNone(view["expires_at"])
        self.assertFalse(should_replace_session(session, "meeting"))
        self.assertTrue(should_replace_session(session, "other"))

    def test_workflow_stops_before_retrieval_for_pending_questions(self):
        events = []
        plan = type("Plan", (), {"tasks": []})()
        run_research_workflow(
            Path("meeting"), [],
            clarification_state=lambda _: {"questions": []},
            user_answers=lambda _: {"answers": []},
            publish_status=lambda _, phase, message: events.append((phase, message)),
            plan_research=lambda *_: plan,
            collect_clarifications=lambda *_: ([{"id": 1}], [], True),
            save_json=lambda *_: None,
            finish_research=lambda *_: self.fail("retrieval must wait for the user"),
            max_questions=5,
        )
        self.assertEqual(events[-1][0], "waiting_user")


if __name__ == "__main__":
    unittest.main()


class IdeaPlanningTests(unittest.TestCase):
    def setUp(self):
        self.chunks = [{"chunk_index": i, "speaker": "A", "start_timestamp": i,
                        "end_timestamp": i + 1, "content": str(i)} for i in range(3)]

    def extract(self, output):
        from ideaagent.idea_cards.extractor import extract_ideas
        return extract_ideas('test', self.chunks, lambda *a, **kw: output)

    def test_zero_ideas_and_invalid_evidence(self):
        self.assertEqual(self.extract({'ideas': []}).ideas, [])
        item = dict(title='t', description='d', motivation='m', stage='s', evidence_ids=[99])
        with self.assertRaises(ValueError):
            self.extract({'ideas': [item]})

    def test_order_ids_and_evidence_deduplication(self):
        item = dict(title='t', description='d', motivation='m', stage='s')
        ideas = self.extract({'ideas': [dict(item, evidence_ids=[2, 2]), dict(item, evidence_ids=[0])]}).ideas
        self.assertEqual([i.idea_id for i in ideas], ['test-I01', 'test-I02'])
        self.assertEqual(ideas[1].evidence_ids, [2])

    def test_each_idea_receives_full_transcript_and_can_cite_other_evidence(self):
        from ideaagent.research.pipeline import plan_research
        from unittest.mock import Mock
        ideas = self.extract({'ideas': [dict(title='t', description='d', motivation='m', stage='s', evidence_ids=[0]),
                                       dict(title='u', description='e', motivation='m', stage='s', evidence_ids=[1])]}).ideas
        task = dict(id=1, question='q', reason='r', routes=['route'], evidence_ids=[2], source_type='web', query='public', depends_on=[])
        client = Mock(return_value={'stage': 's', 'tasks': [task]})
        for idea in ideas:
            result = plan_research(self.chunks, complete=client, target_idea=idea)
            self.assertEqual(result.tasks[0].evidence_ids, [2])
        self.assertEqual(client.call_count, 2)
        self.assertEqual(client.call_args_list[0].args[1]['transcript'], client.call_args_list[1].args[1]['transcript'])
        self.assertEqual(len(client.call_args.args[1]['transcript']), 3)
        client.return_value = {'stage': '', 'tasks': []}
        self.assertEqual(plan_research(self.chunks, complete=client, target_idea=ideas[0]).tasks, [])
        client.return_value = {'stage': 's', 'tasks': [dict(task, id=i, query=f'public {i}') for i in range(1, 11)]}
        self.assertEqual(len(plan_research(self.chunks, complete=client, target_idea=ideas[0]).tasks), 10)
        self.assertIn('最多输出10项任务', client.call_args.args[0])
        client.return_value = {'stage': 's', 'tasks': [dict(task, id=i, query=f'public {i}') for i in range(1, 12)]}
        with self.assertRaises(RuntimeError):
            plan_research(self.chunks, complete=client, target_idea=ideas[0])

    def test_experiment_import_does_not_import_web_application(self):
        import subprocess
        import sys
        from pathlib import Path
        root = Path(__file__).resolve().parents[2]
        code = "import runpy,sys;runpy.run_path('experiments/question_breakdown/run_idea_planning.py');assert 'ideaagent.app' not in sys.modules"
        subprocess.run([sys.executable, '-B', '-c', code], cwd=root, check=True)



class IdeaExperimentRecoveryTests(unittest.TestCase):
    def test_partial_failure_resume_and_zero_ideas(self):
        import runpy
        import tempfile
        import json
        from pathlib import Path
        from unittest.mock import Mock, patch
        module = runpy.run_path('experiments/question_breakdown/run_idea_planning.py')
        run = module['run_meeting']
        chunks = [{"chunk_index": 0, "speaker": "A", "start_timestamp": 0,
                   "end_timestamp": 1, "content": "text"}]
        idea = dict(title='t', description='d', motivation='m', stage='s', evidence_ids=[0])
        client = Mock(side_effect=[{'ideas': [idea, dict(idea, title='other')]},
                                   RuntimeError('failure'), RuntimeError('failure'), {'stage': '', 'tasks': []}])
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary) / 'test'
            with patch.dict(run.__globals__, load_transcript=lambda _: chunks):
                run('test', folder, {}, client)
                result = json.loads((folder / 'plans.json').read_text(encoding='utf-8'))
                self.assertEqual(result['status'], 'partial')
                self.assertEqual(client.call_count, 4)
                client.reset_mock(side_effect=True)
                client.return_value = {'stage': '', 'tasks': []}
                run('test', folder, {}, client)
                self.assertEqual(client.call_count, 1)
                run('test', folder, {}, client)
                self.assertEqual(client.call_count, 1)
                empty = Mock(return_value={'ideas': []})
                run('empty', Path(temporary) / 'empty', {}, empty)
                self.assertEqual(empty.call_count, 1)



class IdeaExperimentInputTests(unittest.TestCase):
    def test_resume_rejects_changed_inputs_and_configuration(self):
        import runpy
        import tempfile
        import sys
        from pathlib import Path
        from unittest.mock import patch
        module = runpy.run_path('experiments/question_breakdown/run_idea_planning.py')
        main = module['main']
        save = module['save']
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            batch, runs = root / 'batch', root / 'runs'
            save(batch / 'manifest.json', {'items': [{'id': 'one'}]})
            save(batch / 'results/one/audio.json', {'segments': []})
            config = {'model': module['MODEL'], 'thinking': 'disabled', 'max_tokens': 4096,
                      'prompt_version': module['PROMPT_VERSION'], 'source_hashes': {}}
            manifest = {'config': config, 'meetings': ['one'], 'inputs': {'one': {'sha256': 'old', 'path': 'old'}}}
            save(runs / 'trial/manifest.json', manifest)
            with patch.dict(main.__globals__, ROOT=root, BATCH=batch, RUNS=runs, fingerprint=lambda: {}), \
                 patch.object(sys, 'argv', ['runner', '--resume', 'trial']):
                with self.assertRaisesRegex(RuntimeError, 'transcript changed'):
                    main()
                manifest['config']['model'] = 'changed'
                save(runs / 'trial/manifest.json', manifest)
                with self.assertRaisesRegex(RuntimeError, 'configuration changed'):
                    main()



class ConfirmedMeetingFactTests(unittest.TestCase):
    def test_facts_are_grounded_and_passed_to_planner(self):
        from ideaagent.idea_cards.extractor import extract_ideas
        from ideaagent.research.pipeline import plan_research
        from unittest.mock import Mock
        chunks = [{'chunk_index': 0, 'speaker': 'A', 'start_timestamp': 0,
                   'end_timestamp': 1, 'content': 'Only design a TV remote.'}]
        payload = {'ideas': [{'title': 't', 'description': 'd', 'motivation': 'm',
                             'stage': 's', 'evidence_ids': [0]}],
                   'confirmed_facts': [{'text': 'Only TV', 'evidence_ids': [0]}]}
        result = extract_ideas('test', chunks, lambda *a, **kw: payload)
        client = Mock(return_value={'stage': '', 'tasks': []})
        facts = [f.model_dump() for f in result.confirmed_facts]
        plan_research(chunks, complete=client, target_idea=result.ideas[0], confirmed_facts=facts)
        self.assertEqual(client.call_args.args[1]['confirmed_facts'], facts)
        payload['confirmed_facts'][0]['evidence_ids'] = [99]
        with self.assertRaises(ValueError):
            extract_ideas('test', chunks, lambda *a, **kw: payload)
        payload['confirmed_facts'][0]['evidence_ids'] = [False]
        with self.assertRaises(ValueError):
            extract_ideas('test', chunks, lambda *a, **kw: payload)
