"""Static PostgreSQL mapping checks, not DB/session/transaction integration."""

import unittest

from sqlalchemy import CheckConstraint, UniqueConstraint
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.schema import CreateTable

from app.database.models import AnalysisCase, Base, ModuleExecution, Signal
from app.database.repository import AnalysisRepository


class MetadataContractTests(unittest.TestCase):
    def checks(self, model):
        return " ".join(str(item.sqltext) for item in model.__table__.constraints if isinstance(item, CheckConstraint))

    def test_three_postgresql_tables_compile_without_connection(self):
        self.assertEqual({"analysis_case", "signal", "module_execution"}, set(Base.metadata.tables))
        for table in Base.metadata.sorted_tables:
            with self.subTest(table=table.name):
                ddl = str(CreateTable(table).compile(dialect=postgresql.dialect()))
                self.assertIn("CREATE TABLE", ddl)
                self.assertIn("UUID", ddl)
                self.assertFalse(table.c.id.nullable)

    def test_children_reference_case_and_cascade(self):
        for model in (Signal, ModuleExecution):
            key = next(iter(model.__table__.c.case_id.foreign_keys))
            self.assertEqual("analysis_case.id", key.target_fullname)
            self.assertEqual("CASCADE", key.ondelete)
            self.assertFalse(model.__table__.c.case_id.nullable)
            self.assertTrue(any("case_id" in index.columns for index in model.__table__.indexes))

    def test_risk_score_null_and_hard_authority_constraints_declared(self):
        self.assertIn("risk_score IS NULL", self.checks(AnalysisCase))
        checks = self.checks(Signal)
        self.assertIn("source = 'rule'", checks)
        self.assertIn("severity IN ('high','critical')", checks)
        self.assertIn("char_length(evidence_masked) <= 320", checks)

    def test_duplicate_module_execution_constraint_declared(self):
        unique = [set(item.columns.keys()) for item in ModuleExecution.__table__.constraints if isinstance(item, UniqueConstraint)]
        self.assertIn({"case_id", "module"}, unique)

    def test_only_metadata_fields_and_jsonb_are_mapped(self):
        for table in Base.metadata.tables.values():
            self.assertFalse({"raw_url", "raw_input", "prompt", "transcript", "file", "api_key"} & set(table.columns.keys()))
        self.assertIsInstance(AnalysisCase.__table__.c.entities_masked.type, JSONB)
        self.assertIsInstance(Signal.__table__.c.contributors.type, JSONB)
        self.assertTrue(AnalysisCase.__table__.c.created_at.type.timezone)

    def test_repository_is_explicit_protocol_pending_session_contract(self):
        self.assertTrue(AnalysisRepository._is_protocol)
        self.assertTrue(callable(AnalysisRepository.save_analysis))
        # This intentionally does not instantiate a pretend successful repository.


if __name__ == "__main__":
    unittest.main()
