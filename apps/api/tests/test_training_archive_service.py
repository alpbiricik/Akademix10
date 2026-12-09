import json
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from app.schemas.dtos import (
    AuthoringMediaAssetDTO,
    AuthoringModuleDraftDTO,
    AuthoringStateDraftDTO,
    AuthoringTemplateDraftDTO,
    AuthoringTransitionDTO,
    TrainingImportDTO,
)
from app.services import training_archive_service
from app.services.training_archive_service import ArchiveValidationError, _known_leadership_invariants, analyze_training_archive, validate_draft


VIDEO_NAMES = [
    "Modül 2 video 1 AçılışTanışma videosu.mp4",
    "Modül 2 video 2.mp4",
    "Modül 2 video 3.mp4",
    "Modül 2 video 4.mp4",
    "Modül 2 video 5.mp4",
    "Modül 2 video 6.mp4",
    "Modül 2 video 7 _ VAKA GİRİŞİ.mp4",
    "Modül 2 video 7 A seçildi ise.mp4",
    "Modül 2 video 7 B seçildi ise.mp4",
    "Modül 2 video 7 C seçildi ise.mp4",
    "Modül 2 video 7 D seçildi ise.mp4",
    "Modül 2 video 8.mp4",
    "Modül 2 video 9.mp4",
    "Modül 2 video 10.mp4",
    "Modül 2 video 11.mp4",
]


def _docx_bytes(path: Path, text: str) -> bytes:
    with zipfile.ZipFile(path, "w") as document:
        document.writestr(
            "word/document.xml",
            "<?xml version='1.0' encoding='UTF-8' standalone='yes'?>"
            "<w:document xmlns:w='http://schemas.openxmlformats.org/wordprocessingml/2006/main'>"
            f"<w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>",
        )
    return path.read_bytes()


class TrainingArchiveServiceTests(unittest.TestCase):
    def test_known_package_rejects_provider_draft_that_drops_required_media(self):
        class Provider:
            def __init__(self):
                self.called = False

            def generate_draft(self, source_text, media):
                self.called = True
                return {
                    "template": {"title": "AI source revision"},
                    "module": {"title": "Revised module"},
                    "states": [
                        {"draftKey": "opening", "order": 1, "title": "Revised opening", "type": "video", "completionRule": "viewed", "mediaFileName": media[0]["fileName"], "transitions": [{"targetDraftKey": "final", "when": {}}]},
                        {"draftKey": "final", "order": 2, "title": "Finish", "type": "final", "completionRule": "manual", "transitions": []},
                    ],
                }

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = _docx_bytes(root / "source.docx", "GÜVEN OLUŞTURAN LİDERLİK kaynak revizyonu")
            archive_path = root / "training.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("source.docx", source)
                for index, name in enumerate(VIDEO_NAMES):
                    archive.writestr(name, f"video-{index}".encode())
            provider = Provider()
            draft, media_paths = analyze_training_archive(archive_path, provider=provider)
            try:
                self.assertTrue(provider.called)
                self.assertEqual("Güven Oluşturan Liderlik", draft.template.title)
                self.assertEqual(26, len(draft.states))
                self.assertEqual(15, len({state.mediaAssetKey for state in draft.states if state.mediaAssetKey}))
                self.assertIn("ai_draft_rejected", {issue.code for issue in draft.issues})
            finally:
                if media_paths:
                    shutil.rmtree(next(iter(media_paths.values())).parents[1], ignore_errors=True)

    def test_graph_cycle_and_missing_answer_rubric_block_publication(self):
        media = AuthoringMediaAssetDTO(
            assetKey="asset", fileName="video.mp4", contentType="video/mp4",
            byteSize=5, sha256="0" * 64, uploadStatus="uploaded",
        )
        draft = TrainingImportDTO(
            importId="00000000-0000-0000-0000-000000000099",
            status="draft",
            template=AuthoringTemplateDraftDTO(title="Unsafe graph"),
            module=AuthoringModuleDraftDTO(title="Unsafe graph"),
            mediaAssets=[media],
            states=[
                AuthoringStateDraftDTO(draftKey="answer", order=1, title="Answer", type="question", completionRule="answered", transitions=[AuthoringTransitionDTO(targetDraftKey="loop")]),
                AuthoringStateDraftDTO(draftKey="loop", order=2, title="Loop", type="video", mediaAssetKey="asset", transitions=[AuthoringTransitionDTO(targetDraftKey="answer")]),
                AuthoringStateDraftDTO(draftKey="final", order=3, title="Final", type="final", completionRule="manual"),
            ],
        )
        validated = validate_draft(draft)
        codes = {issue.code for issue in validated.issues}
        self.assertFalse(validated.canPublish)
        self.assertIn("cyclic_training_graph", codes)
        self.assertIn("missing_rubric", codes)
        self.assertIn("unreachable_state", codes)

    def test_trust_leadership_package_builds_reviewable_branch_graph(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            docx_path = root / "source.docx"
            source = _docx_bytes(docx_path, "GÜVEN OLUŞTURAN LİDERLİK")
            archive_path = root / "training.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("Güven Oluşturan Liderlik.docx", source)
                for index, name in enumerate(VIDEO_NAMES):
                    archive.writestr(f"Videolar/{name}", f"video-{index}".encode())

            draft, media_paths = analyze_training_archive(archive_path)
            try:
                self.assertTrue(draft.canPublish)
                self.assertEqual("draft", draft.status)
                self.assertEqual(15, len(draft.mediaAssets))
                self.assertEqual(26, len(draft.states))
                choice = next(state for state in draft.states if state.draftKey == "choice-07")
                self.assertEqual({"A", "B", "C", "D"}, {edge.when["answerEquals"] for edge in choice.transitions})
                self.assertEqual("case-07", choice.interactionConfig["branchGroup"])
                self.assertTrue(all(option.get("evaluation", {}).get("dimensionScores") for option in choice.interactionConfig["options"]))
                video8 = next(state for state in draft.states if state.draftKey == "video-08")
                self.assertEqual("video_choice_overlay", video8.interactionConfig["kind"])
                self.assertTrue(all(option.get("evaluation", {}).get("feedback") for option in video8.interactionConfig["options"]))
                self.assertEqual("final", draft.states[-1].type)
                self.assertEqual("video-11", draft.states[-2].draftKey)
                conversations = [state for state in draft.states if state.conversationConfig]
                self.assertGreater(len(conversations), 1)
                self.assertTrue(conversations[0].conversationConfig.greetLearner)
                self.assertTrue(all(not state.conversationConfig.greetLearner for state in conversations[1:]))
                video1 = next(state for state in draft.states if state.draftKey == "video-01")
                branch_a = next(state for state in draft.states if state.draftKey == "video-07-a")
                video1.mediaAssetKey, branch_a.mediaAssetKey = branch_a.mediaAssetKey, video1.mediaAssetKey
                self.assertTrue(validate_draft(draft).canPublish)
                self.assertFalse(_known_leadership_invariants(draft))
            finally:
                if media_paths:
                    shutil.rmtree(next(iter(media_paths.values())).parents[1], ignore_errors=True)

    def test_manifest_symbolic_media_and_transition_keys_are_supported(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            docx_path = root / "source.docx"
            source = _docx_bytes(docx_path, "Generic leadership source")
            manifest = {
                "template": {"title": "Manifest training"},
                "module": {"title": "Module"},
                "media": [{"key": "opening", "file": "opening.mp4"}],
                "states": [
                    {"key": "video", "order": 1, "title": "Video", "type": "video", "mediaAssetKey": "opening", "transitions": {"defaultNextStateKey": "final"}},
                    {"key": "final", "order": 2, "title": "Finish", "type": "final", "completionRule": "manual"},
                ],
            }
            archive_path = root / "training.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("source.docx", source)
                archive.writestr("opening.mp4", b"video")
                archive.writestr("training-manifest.json", json.dumps(manifest))
            draft, media_paths = analyze_training_archive(archive_path)
            try:
                self.assertTrue(draft.canPublish)
                self.assertEqual(draft.mediaAssets[0].assetKey, draft.states[0].mediaAssetKey)
                self.assertEqual("final", draft.states[0].transitions[0].targetDraftKey)
            finally:
                if media_paths:
                    shutil.rmtree(next(iter(media_paths.values())).parents[1], ignore_errors=True)

    def test_archive_path_traversal_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            archive_path = Path(temporary) / "unsafe.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("../escape.mp4", b"no")
            with self.assertRaises(ArchiveValidationError):
                analyze_training_archive(archive_path)

    def test_manifest_parse_limit_is_enforced_before_json_decode(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = _docx_bytes(root / "source.docx", "Generic leadership source")
            archive_path = root / "oversized-manifest.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("source.docx", source)
                archive.writestr("opening.mp4", b"video")
                archive.writestr("training-manifest.json", b"{" + (b" " * 100) + b"}")
            with patch.object(training_archive_service, "MAX_MANIFEST_BYTES", 32):
                with self.assertRaisesRegex(ArchiveValidationError, "parse limit"):
                    analyze_training_archive(archive_path)


if __name__ == "__main__":
    unittest.main()
