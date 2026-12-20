import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import idea_agent as agent
from ideaagent.meetings.memory import MemoryStore
from ideaagent.meetings.organizer import OrganizerService, create_router
from ideaagent.meetings.store import MeetingStore
from ideaagent.models import ResearchPlan
from fastapi import FastAPI
from uuid import UUID
from ideaagent.meetings.organizer import PublishInput


class IdeaGraphWorkflowTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.store = MeetingStore(self.root / "runtime")
        self.pipeline = Mock(wraps=agent)
        self.pipeline.MAX_CLARIFICATION_QUESTIONS = 5
        self.pipeline.MAX_CLARIFICATION_ATTEMPTS = 3
        self.memory = MemoryStore(self.store, self.pipeline)
        self.service = OrganizerService(self.root, self.pipeline, self.store, self.memory)
        self.memory.identify = Mock(return_value=[])
        self.memory.candidates = Mock(return_value=[])
        self.chunks = [{"chunk_index": 0, "speaker": "A", "start_timestamp": "00:00:01",
                        "end_timestamp": "00:00:02", "content": "Consider the earlier constraint and testing method."}]
        self.current = self.store.create_meeting("Current", "current.wav", status="draft")
        self.pipeline.plan_ideas.return_value = ResearchPlan(stage="", tasks=[], meeting_note="Decision")

    def history(self, label, timestamp):
        meeting_id = self.store.create_meeting(label, "old.wav", status="draft")
        with self.store.connect() as db:
            db.execute("UPDATE meetings SET created_at=?,revision=1 WHERE id=?", (timestamp, meeting_id))
            db.execute("INSERT INTO meeting_memories VALUES (?,?,?,?)", (meeting_id, label, "[]", 1))
        self.service.cards.save(meeting_id, 1, {"status": "ready", "idea": label})
        return meeting_id

    def generate(self, folder, chunks, plan, **kwargs):
        agent.replace_json(folder / "report.json", {"report_markdown": "Saved report"})
        (folder / "report.md").write_text("Saved report", encoding="utf-8")
        kwargs["card_store"].save(folder.name, kwargs["report_revision"], {"status": "ready", "idea": "New proposal"})
        return False

    def test_ordered_graph_history_saved_and_feedback_is_idempotent(self):
        first = self.history("Old constraint", "2020-01-01")
        second = self.history("Test method", "2020-01-02")
        self.pipeline.plan_ideas.return_value.history_ids = [first]
        self.memory.candidates.return_value = [next(c for c in self.memory.graph_candidates(self.current, self.service.cards) if c["id"] == first)]
        self.pipeline.generate_result.side_effect = self.generate
        selection = {"selected_ids": [first, second], "seeds": [first], "paths": {second: [first, second]}, "scores": {}, "edges": []}
        with patch("ideaagent.meetings.organizer.retrieve", return_value=selection), patch("ideaagent.meetings.organizer.detect_intent", side_effect=RuntimeError("intent")), patch("ideaagent.meetings.organizer.detect_mentions", return_value=[]), patch.object(self.service.graph, "ensure_relations"):
            self.service.analyze(self.current, self.chunks)
            self.service.analyze(self.current, self.chunks)
        supplied = self.pipeline.generate_result.call_args.kwargs["history"]
        snapshot = agent.read_json(self.store.meeting_folder(self.current) / "history_context.json", {})
        self.assertEqual([c["id"] for c in supplied], [first, second])
        self.assertEqual(snapshot["selected_ids"], [first, second])
        self.assertEqual([c["source_id"] for c in self.memory.context(self.current)], [first, second])
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM idea_graph_feedback WHERE meeting_id=?", (self.current,)).fetchone()[0], 1)
        self.assertEqual(self.service.cards.load(self.current)["source_report_revision"], 2)
        self.assertEqual(self.service.meeting_detail(self.current)["report"]["idea"], "New proposal")
        self.store.update_meeting(self.current, "draft", "saved")
        self.store.publish_snapshot(self.current, {"idea": "New proposal"}, "Saved report", expected_revision=2)
        self.service.cards.save(self.current, 3, {"status": "ready", "idea": "Changed"})
        snapshot_path = self.store.meeting_folder(self.current) / "published/revisions/1/report.json"
        self.assertEqual(json.loads(snapshot_path.read_text(encoding="utf-8"))["idea"], "New proposal")

    def test_two_ideas_in_one_meeting_remain_independent(self):
        source = self.history("Remote", "2020-01-01")
        a, b, c = [f"{source}-I{i:02d}" for i in (1, 2, 3)]
        self.service.cards.save_many(source, 1, [
            {"idea_id": a, "status": "ready", "idea": "Finder", "title": "Finder"},
            {"idea_id": b, "status": "ready", "idea": "Layout", "title": "Layout"},
            {"idea_id": c, "status": "failed", "idea": None},
        ])
        cards = self.memory.graph_candidates(self.current, self.service.cards)
        self.assertEqual([card["id"] for card in cards], [a, b])
        self.assertIsNone(self.service.cards.idea(source))
        edge = {"source_id": b, "target_id": a, "relation": "dependency",
                "base_weight": 0.6, "reason": "The layout needs a finder button."}
        self.service.graph.ensure_relations(cards, Mock(return_value={"edges": [edge]}))
        self.memory.candidates.return_value = [{"id": source}]
        self.pipeline.plan_ideas.return_value.history_ids = [b]
        self.pipeline.generate_result.side_effect = self.generate
        self.pipeline.complete.return_value = {"edges": [], "intent": "neutral", "mentions": []}
        self.service.analyze(self.current, self.chunks)
        self.assertEqual([item["id"] for item in self.pipeline.plan_ideas.call_args.kwargs["history"]], [a, b])
        self.assertEqual([item["summary"] for item in self.pipeline.generate_result.call_args.kwargs["history"]],
                         ["Layout", "Finder"])
        snapshot = agent.read_json(self.store.meeting_folder(self.current) / "history_context.json", {})
        self.assertEqual(snapshot["graph"]["paths"][a], [b, a])
        self.assertEqual([row["source_id"] for row in self.memory.context(self.current)], [b, a])
        with self.store.connect() as db:
            pair = db.execute("SELECT first_id,second_id FROM idea_graph_feedback WHERE meeting_id=?",
                              (self.current,)).fetchone()
            self.assertEqual(tuple(pair), (a, b))
        from ideaagent.meetings.organizer import HistoryInput
        router = create_router(self.service)
        exclude = next(r.endpoint for r in router.routes if r.path.endswith("/{meeting_id}/history"))
        exclude(UUID(self.current), HistoryInput(excluded_ids=[a]))
        self.assertEqual([card["id"] for card in self.memory.graph_candidates(self.current, self.service.cards)], [b])
        self.service.delete_meeting(source)
        with self.store.connect() as db:
            for table in ("idea_graph_pair_candidates", "idea_graph_pair_decisions", "idea_graph_feedback"):
                self.assertEqual(db.execute(f"SELECT count(*) FROM {table}").fetchone()[0], 0)

    def test_fresh_ideas_and_mentions_use_card_ids_even_for_identical_text(self):
        from ideaagent.idea_graph import detect_mentions, judge_pair

        a, b = [f"{self.current}-I{i:02d}" for i in (1, 2)]

        def generate(folder, chunks, plan, **kwargs):
            kwargs["card_store"].save_many(folder.name, kwargs["report_revision"], [
                {"idea_id": key, "status": "ready", "idea": "Shared text"} for key in (a, b)])
            return False

        self.pipeline.generate_result.side_effect = generate
        self.pipeline.complete.return_value = {"edges": []}
        self.service.analyze(self.current, self.chunks)
        cards = self.pipeline.complete.call_args.args[1]["cards"]
        self.assertEqual([card["idea_id"] for card in cards], [a, b])
        with self.store.connect() as db:
            pair = db.execute("SELECT first_id,second_id FROM idea_graph_pair_decisions").fetchone()
            self.assertEqual(tuple(pair), (a, b))
        wrong = {"source_id": self.current, "target_id": a, "relation": "objection",
                 "reason": "Wrong ID", "base_weight": 0.5}
        with self.assertRaises(ValueError):
            judge_pair(*cards, Mock(return_value={"edges": [wrong]}))
        mention = {"card_ids": [a, b], "reason": "Compare the two ideas",
                   "evidence": [{"card_id": a, "chunk_index": 0, "quote": "constraint"},
                                {"card_id": b, "chunk_index": 0, "quote": "testing method"}]}
        pairs = detect_mentions(cards, self.chunks, Mock(return_value={"mentions": [mention]}))
        self.assertEqual([(p["source_id"], p["target_id"]) for p in pairs], [(a, b)])

    def test_failed_report_does_not_submit_feedback(self):
        self.pipeline.generate_result.side_effect = RuntimeError("report failed")
        with patch.object(self.service.graph, "replace_feedback") as feedback:
            with self.assertRaisesRegex(RuntimeError, "report failed"):
                self.service.analyze(self.current, self.chunks)
            feedback.assert_not_called()
        self.assertEqual(self.store.meeting(self.current)["revision"], 0)

    def test_graph_failure_keeps_direct_history_and_partial_skips_feedback(self):
        first = self.history("Old idea", "2020-01-01")
        self.pipeline.plan_ideas.return_value.history_ids = [first]
        self.memory.candidates.return_value = self.memory.graph_candidates(self.current, self.service.cards)
        self.pipeline.generate_result.side_effect = lambda *args, **kwargs: (self.generate(*args, **kwargs) or True)
        with patch("ideaagent.meetings.organizer.retrieve", side_effect=RuntimeError("graph")), patch("ideaagent.meetings.organizer.detect_intent", return_value="neutral"), patch.object(self.service.graph, "ensure_relations"), patch.object(self.service.graph, "replace_feedback") as feedback:
            self.service.analyze(self.current, self.chunks)
            feedback.assert_not_called()
        self.assertEqual([c["id"] for c in self.pipeline.generate_result.call_args.kwargs["history"]], [first])

    def test_filtering_and_http_card_download_publication(self):
        old = self.history("Old idea", "2020-01-01")
        future = self.history("Future idea", "2099-01-01")
        stale = self.history("Stale idea", "2020-01-02")
        excluded = self.history("Excluded idea", "2020-01-03")
        with self.store.connect() as db:
            db.execute("UPDATE meetings SET stale=1 WHERE id=?", (stale,))
            db.execute("UPDATE meetings SET excluded_history=? WHERE id=?", (json.dumps([excluded]), self.current))
        self.assertEqual([c["id"] for c in self.memory.graph_candidates(self.current, self.service.cards)], [old])
        folder = self.store.meeting_folder(self.current)
        agent.replace_json(folder / "report.json", {"report_markdown": "Report"})
        self.service.cards.save(self.current, 0, {"status": "ready", "idea": "Independent card"})
        router = create_router(self.service)
        routes = {route.path: route.endpoint for route in router.routes}
        response = routes["/api/organizer/meetings/{meeting_id}/report.json"](UUID(self.current))
        self.assertEqual(json.loads(response.body)["idea"], "Independent card")
        published = routes["/api/organizer/meetings/{meeting_id}/publish"](UUID(self.current), PublishInput())
        self.assertEqual(published["draft_revision"], 0)
        self.service.cards.save(self.current, 1, {"status": "ready", "idea": "Changed card"})
        saved = agent.read_json(folder / "published/revisions/1/report.json", {})
        self.assertEqual(saved["idea"], "Independent card")

    def test_waiting_for_clarification_does_not_generate_or_reinforce(self):
        question = {"id": 1, "question": "Which constraint?", "reason": "Decision", "attempts": 0, "defaulted": False}
        with patch.object(self.service, "_new_questions", return_value=([question], [])), patch.object(self.service, "_write_provenance"), patch.object(self.service.graph, "replace_feedback") as feedback:
            status, _ = self.service.analyze(self.current, self.chunks)
        self.assertEqual(status, "waiting_user")
        self.pipeline.generate_result.assert_not_called()
        feedback.assert_not_called()

    def test_prefilter_bounds_judging_for_21_cards(self):
        from ideaagent.idea_graph.prefilter import rank_pairs
        cards = [{"meeting_id": f"card-{index:02d}", "idea": f"research proposal number {index}",
                  "content_hash": f"hash-{index}"} for index in range(21)]
        pairs = rank_pairs(cards, limit=8)
        self.assertLessEqual(len(pairs), 84)
        complete = Mock(return_value={"edges": []})
        self.service.graph.ensure_relations(cards, complete, pairs=pairs)
        self.assertLessEqual(complete.call_count, 84)
        self.assertEqual(complete.call_count, len(pairs))
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM idea_graph_pair_candidates").fetchone()[0], len(pairs))


if __name__ == "__main__":
    unittest.main()



class MultiIdeaWorkflowTests(unittest.TestCase):
    def test_full_text_clarification_resume_and_independent_cards(self):
        from ideaagent.research.service import plan_meeting_ideas
        from ideaagent.idea_cards.store import CardStore
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            from uuid import uuid4
            meeting_id = str(uuid4())
            folder = root / meeting_id
            folder.mkdir()
            chunks = [{'chunk_index': i, 'content': text, 'speaker': 'A', 'start_timestamp': i,
                       'end_timestamp': i+1, 'events': []} for i, text in enumerate(['Large buttons', 'Locate remote', 'Only television'])]
            seen = []
            def complete(instruction, data, json_output=False):
                if 'target_idea' in data:
                    seen.append(data)
                    answered = bool(data['user_answers'])
                    return {'stage': 'explore', 'tasks': [dict(id=1, question='User goal?' if not answered else 'Public evidence?',
                        reason='choose direction', routes=['route'], evidence_ids=[2],
                        source_type='web' if answered else 'user', query='public evidence' if answered else '', depends_on=[])]}
                if 'report_markdown' in data:
                    return {'idea': 'A grounded proposal'}
                return {'ideas': [dict(title=title, description=title, motivation='need', stage='explore', evidence_ids=[i])
                                 for i,title in enumerate(['Buttons', 'Locate'])],
                        'confirmed_facts': [{'text': 'Only TV', 'evidence_ids': [2]}]}
            first = plan_meeting_ideas(folder, chunks, complete=complete)
            second = plan_meeting_ideas(folder, chunks, complete=complete, answers=[{'question':'User goal?','answer':'home'}])
            self.assertEqual([x['idea']['idea_id'] for x in first.ideas], [x['idea']['idea_id'] for x in second.ideas])
            self.assertEqual(len(seen), 4)
            self.assertTrue(all(len(d['transcript'])==3 and d['confirmed_facts'] for d in seen))
            self.assertEqual([t.id for t in second.tasks], [1, 2])
            self.assertEqual(len({t.idea_id for t in second.tasks}), 2)
            cards = CardStore(root / 'runtime')
            with patch.object(agent, 'complete', side_effect=complete), \
                 patch.object(agent, 'synthesize_research', return_value=(None, {})), \
                 patch.object(agent, 'execute_task', return_value={'status':'no_evidence','message':'No public source','sources':[]}) as execute:
                self.assertFalse(agent.generate_result(folder, chunks, second, card_store=cards, report_revision=1))
                self.assertEqual(execute.call_count, 2)
            stored = cards.load_all(meeting_id, revision=1)
            self.assertEqual(len(stored), 2)
            self.assertTrue(all(c['status']=='ready' and c['evidence_ids'] for c in stored))
            self.assertEqual(cards.load_all(meeting_id, revision=2), [])
            report = json.loads((folder/'report.json').read_text(encoding='utf-8'))
            self.assertEqual(len(report['ideas']), 2)
            self.assertEqual(len(list((folder/'ideas').glob('*/research.json'))), 2)
            self.assertEqual(len(list((folder/'ideas').glob('*/input.json'))), 0)

    def test_empty_meeting_and_failed_idea_are_distinct(self):
        from ideaagent.research.service import plan_meeting_ideas
        from ideaagent.idea_cards.store import CardStore
        from uuid import uuid4
        with tempfile.TemporaryDirectory() as temporary:
            folder=Path(temporary)/str(uuid4());folder.mkdir()
            chunks=[{'chunk_index':0,'content':'hello','speaker':'A','start_timestamp':0,'end_timestamp':1,'events':[]}]
            plan=plan_meeting_ideas(folder,chunks,complete=lambda *a,**kw:{'ideas':[]})
            cards=CardStore(Path(temporary)/'runtime')
            self.assertTrue(plan.idea_mode)
            self.assertFalse(agent.generate_result(folder,chunks,plan,card_store=cards,report_revision=1))
            self.assertEqual(cards.load_all(folder.name,revision=1),[])
            plan.ideas=[{'status':'failed','error':'model unavailable','idea':{'idea_id':folder.name+'-I01','title':'failed','description':'d','evidence_ids':[0]}}]
            self.assertTrue(agent.generate_result(folder,chunks,plan,card_store=cards,report_revision=2))
            self.assertEqual(cards.load_all(folder.name,revision=2)[0]['status'],'failed')



class MultiIdeaClarificationTests(unittest.TestCase):
    def test_formal_service_resumes_shared_transcript_after_answer(self):
        from ideaagent.research.service import plan_meeting_ideas
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);store=MeetingStore(root/'runtime')
            pipeline=Mock(wraps=agent)
            pipeline.MAX_CLARIFICATION_QUESTIONS=5;pipeline.MAX_CLARIFICATION_ATTEMPTS=3
            memory=MemoryStore(store,pipeline)
            memory.identify=Mock(return_value=[]);memory.candidates=Mock(return_value=[])
            memory.graph_candidates=Mock(return_value=[])
            service=OrganizerService(root,pipeline,store,memory)
            meeting_id=store.create_meeting('Synthetic clarification test','synthetic.json',status='recorded')
            chunks=[dict(chunk_index=i,content=t,speaker='A',start_timestamp=i,end_timestamp=i+1,events=[])
                    for i,t in enumerate(['Buttons','Finder','TV only'])]
            extraction_calls=[]
            def model(instruction,data,json_output=False):
                if 'target_idea' in data:
                    title=data['target_idea']['title'];answered=bool(data['user_answers'])
                    self.assertEqual(len(data['transcript']),3)
                    return {'stage':'explore','tasks':[dict(id=1,question=title+' public' if answered else title+' preference',
                        reason='decide',routes=[title],evidence_ids=[2],source_type='web' if answered else 'user',
                        query=title+' public evidence' if answered else '',depends_on=[])]}
                if 'report_markdown' in data:
                    return {'idea':'A grounded idea'}
                extraction_calls.append(data)
                return {'ideas':[dict(title=t,description=t,motivation='m',stage='s',evidence_ids=[i])
                                 for i,t in enumerate(['Buttons','Finder'])]}
            pipeline.plan_ideas.side_effect=lambda folder,cs,*args,**kw: plan_meeting_ideas(folder,cs,
                complete=model,answers=args[0],default_questions=args[1],allow_user_questions=args[2],**kw)
            with patch.object(agent,'complete',side_effect=model), \
                 patch.object(agent,'synthesize_research',return_value=(None,{})), \
                 patch.object(agent,'execute_task',return_value={'status':'no_evidence','message':'none','sources':[]}), \
                 patch.object(service.graph,'ensure_relations'),patch.object(service.graph,'replace_feedback'):
                status,_=service.analyze(meeting_id,chunks)
                self.assertEqual(status,'waiting_user')
                batch=store.pending_batch(meeting_id)
                self.assertEqual(len(batch['questions']),2)
                self.assertTrue(all(q['idea_ids'] and q['idea_titles'] for q in batch['questions']))
                store.open_batch(batch['id'],meeting_id)
                store.submit_batch(batch['id'],meeting_id,[{'id':q['id'],'answer':'home users'} for q in batch['questions']],
                                   action='submit',max_attempts=3)
                status,_=service.analyze(meeting_id,chunks)
                self.assertEqual(status,'draft')
                self.assertEqual(len(extraction_calls),1)
                detail=service.meeting_detail(meeting_id)
                self.assertEqual(len(detail['report']['ideas']),2)
                self.assertEqual(detail['questions'],[])
                folder=store.meeting_folder(meeting_id)
                self.assertTrue((folder/'draft_plan.json').is_file())
                store.update_meeting(meeting_id,'draft','saved')
                store.publish_snapshot(meeting_id,detail['report'],detail['report']['markdown'],expected_revision=1)
                snapshot=json.loads((folder/'published/revisions/1/report.json').read_text(encoding='utf-8'))
                self.assertEqual(len(snapshot['ideas']),2)
