import unittest
from uuid import uuid4

from companion.policy import DomainError, authenticate, authorize, authorize_record, independent_checker, scoped_uri


class PolicyTests(unittest.TestCase):
    def test_unknown_identity(self):
        with self.assertRaises(DomainError):
            authenticate("forged")

    def test_cross_workspace(self):
        with self.assertRaises(DomainError):
            authorize(authenticate("demo-operator"), "workspace-west")

    def test_subject_cannot_read_other_patient(self):
        with self.assertRaises(DomainError) as caught:
            authorize_record(authenticate("demo-subject"), "workspace-east", {"workspace": "workspace-east", "subject": "subject-beta"})
        self.assertEqual(caught.exception.status, 404)

    def test_encounter_scope_is_checked(self):
        with self.assertRaises(DomainError):
            authorize_record(authenticate("demo-operator"), "workspace-east", {"workspace": "workspace-east", "encounter": "encounter-b"}, "encounter-a")

    def test_permitted_subject(self):
        authorize_record(authenticate("demo-subject"), "workspace-east", {"workspace": "workspace-east", "subject": "subject-alpha", "encounter": "visit-a"}, "visit-a")

    def test_read_only_auditor(self):
        with self.assertRaises(DomainError):
            authorize(authenticate("demo-auditor"), "workspace-east", "propose")

    def test_no_self_approval(self):
        with self.assertRaises(DomainError):
            independent_checker(authenticate("demo-admin"), "workspace-east", "demo-admin")

    def test_independent_reviewer(self):
        independent_checker(authenticate("demo-reviewer"), "workspace-east", "demo-operator")

    def test_opaque_resource_uri(self):
        identifier = str(uuid4())
        self.assertEqual(scoped_uri(f"context://workspace-east/records/{identifier}", "workspace-east"), identifier)

    def test_resource_injection_and_wrong_workspace(self):
        for uri in ("http://internal/secrets", "context://workspace-west/records/1", "context://workspace-east/records/../../secrets", "context://workspace-east/records/1?patient=other"):
            with self.assertRaises(DomainError):
                scoped_uri(uri, "workspace-east")


if __name__ == "__main__":
    unittest.main()