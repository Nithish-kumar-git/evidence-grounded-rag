"""Hosted behaviour: batch embedding, sample documents and visible retrieval scores."""
from pathlib import Path

from ..pipeline import checked_vector, grounded_answer
from ..service import RagService
from .repository import SAMPLE_OWNER

SAMPLES = Path(__file__).with_name("samples")


class PublicService(RagService):
    upload_wait_seconds = 10  # Visitors do not know about each other, so queue briefly.

    def embed_chunks(self, chunks, check_deadline):
        check_deadline()
        return self.provider.embed_documents([chunk.text for chunk in chunks])

    def samples(self):
        """List the sample documents, indexing any that are missing."""
        indexed = self.repository.list_documents(SAMPLE_OWNER)
        expected = {path.name: path for path in sorted(SAMPLES.glob("*.pdf"))}
        if expected.keys() <= {document["filename"] for document in indexed}:
            return indexed
        with self.repository.seed_lock() as held:
            if held:
                present = {document["filename"] for document in self.repository.list_documents(SAMPLE_OWNER)}
                for name, path in expected.items():
                    if name not in present:
                        self.upload(SAMPLE_OWNER, name, "application/pdf", path.read_bytes())
        return self.repository.list_documents(SAMPLE_OWNER)

    def ask_with_scores(self, owner, question):
        vector = checked_vector(self.provider.embed(question, query=True), self.settings.dimensions)
        # Search without a floor so that visitors can see how close the misses were.
        # Only passages at or above the threshold ever reach the model.
        found = self.repository.search(owner, vector, None, self.settings.top_k, 0.0)
        passages = [passage for passage in found if passage["score"] >= self.settings.min_score]
        result = grounded_answer(question, passages, self.provider)
        return result | {
            "min_score": self.settings.min_score,
            "retrieval": [{"filename": p["filename"], "page": p["page"], "score": round(float(p["score"]), 3),
                           "used": p["score"] >= self.settings.min_score} for p in found],
        }
