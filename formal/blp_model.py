"""
Note Agent — Formal BLP State Machine

Python implementation of the Bell-LaPadula (BLP) security model
as formalized in Section 1.1 of the design document.

This module provides:
1. A formal state machine with subjects, objects, and security labels
2. Verification of BLP properties (Simple Security, *-Property, Tranquility)
3. Noninterference theorem checking
4. State transition validation

Used for formal verification and course theory demonstration.
"""
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Optional


class SecurityLevel(IntEnum):
    """BLP security classification lattice."""
    PUBLIC = 1
    INTERNAL = 2
    CONFIDENTIAL = 3
    EXECUTIVE = 4


@dataclass
class Subject:
    """A BLP subject (authenticated user)."""
    id: str
    name: str
    clearance: SecurityLevel
    roles: set[str] = field(default_factory=set)


@dataclass
class Object:
    """A BLP object (document chunk)."""
    id: str
    name: str
    classification: SecurityLevel
    owner_role: str
    content: str = ""


@dataclass
class AccessAttempt:
    """Record of an access attempt for audit."""
    subject_id: str
    object_id: str
    operation: str  # 'read', 'write', 'execute'
    granted: bool
    reason: str


class BLPStateMachine:
    """Formal BLP state machine implementation.

    State σ = (subjects, objects, access_matrix, audit_log)

    Properties enforced:
    - Simple Security Property (No Read Up): λ(s) >= λ(o) for read
    - *-Property (No Write Down): λ(s) <= λ(o) for write
    - Tranquility Property: λ(o) is immutable after creation
    """

    def __init__(self):
        self.subjects: dict[str, Subject] = {}
        self.objects: dict[str, Object] = {}
        self.audit_log: list[AccessAttempt] = []
        self._original_classifications: dict[str, SecurityLevel] = {}

    def add_subject(self, subject: Subject):
        """Register a subject in the system."""
        self.subjects[subject.id] = subject

    def add_object(self, obj: Object):
        """Register an object with an immutable classification (Tranquility)."""
        self.objects[obj.id] = obj
        self._original_classifications[obj.id] = obj.classification

    def check_simple_security(self, subject: Subject, obj: Object) -> bool:
        """BLP Simple Security Property: No Read Up.

        Subject s may read object o iff λ(s) >= λ(o).
        A user with INTERNAL clearance CANNOT retrieve CONFIDENTIAL chunks.
        """
        return subject.clearance >= obj.classification

    def check_star_property(self, subject: Subject, obj: Object) -> bool:
        """BLP *-Property: No Write Down.

        Subject s may write to object o iff λ(s) <= λ(o).
        The LLM context builder CANNOT inject CONFIDENTIAL content
        into a PUBLIC response.
        """
        return subject.clearance <= obj.classification

    def check_role_access(self, subject: Subject, obj: Object) -> bool:
        """RBAC layer: role membership check.

        access(u, o) requires role(u) ∩ permitted_roles(o) ≠ ∅
        """
        return obj.owner_role in subject.roles

    def check_combined_access(self, subject: Subject, obj: Object, operation: str = "read") -> bool:
        """Combined BLP + RBAC access predicate.

        access(u, o) = TRUE iff λ(u) >= λ(o) AND role(u) ∩ permitted_roles(o) ≠ ∅
        """
        if operation == "read":
            blp_ok = self.check_simple_security(subject, obj)
        elif operation == "write":
            blp_ok = self.check_star_property(subject, obj)
        else:
            blp_ok = False

        rbac_ok = self.check_role_access(subject, obj)
        return blp_ok and rbac_ok

    def attempt_access(self, subject_id: str, object_id: str, operation: str = "read") -> AccessAttempt:
        """Attempt an access and record in audit log."""
        subject = self.subjects.get(subject_id)
        obj = self.objects.get(object_id)

        if not subject:
            attempt = AccessAttempt(subject_id, object_id, operation, False, "Subject not found")
        elif not obj:
            attempt = AccessAttempt(subject_id, object_id, operation, False, "Object not found")
        else:
            granted = self.check_combined_access(subject, obj, operation)
            if not granted:
                reasons = []
                if operation == "read" and not self.check_simple_security(subject, obj):
                    reasons.append(f"BLP Simple Security: clearance {subject.clearance.name} < classification {obj.classification.name}")
                if operation == "write" and not self.check_star_property(subject, obj):
                    reasons.append(f"BLP *-Property: clearance {subject.clearance.name} > classification {obj.classification.name}")
                if not self.check_role_access(subject, obj):
                    reasons.append(f"RBAC: roles {subject.roles} don't include {obj.owner_role}")
                reason = "; ".join(reasons)
            else:
                reason = "Access granted"
            attempt = AccessAttempt(subject_id, object_id, operation, granted, reason)

        self.audit_log.append(attempt)
        return attempt

    def check_tranquility(self) -> bool:
        """Verify Tranquility Property: no classification has changed."""
        for obj_id, obj in self.objects.items():
            if obj_id in self._original_classifications:
                if obj.classification != self._original_classifications[obj_id]:
                    return False
        return True

    def check_noninterference(self, low_subject: Subject, query_results_with: list[Object],
                               query_results_without: list[Object]) -> bool:
        """Check noninterference: observable output must be identical
        whether or not high-clearance documents exist.

        O(u_L, Q, DB_with_secret) = O(u_L, Q, DB_without_secret)
        """
        with_ids = {o.id for o in query_results_with if self.check_combined_access(low_subject, o)}
        without_ids = {o.id for o in query_results_without if self.check_combined_access(low_subject, o)}
        return with_ids == without_ids

    def verify_system_state(self) -> dict:
        """Verify all BLP properties hold in current state."""
        return {
            "tranquility_holds": self.check_tranquility(),
            "total_subjects": len(self.subjects),
            "total_objects": len(self.objects),
            "total_access_attempts": len(self.audit_log),
            "granted_attempts": sum(1 for a in self.audit_log if a.granted),
            "denied_attempts": sum(1 for a in self.audit_log if not a.granted),
        }


    @classmethod
    def load_from_database(cls):
        """Load the current system state from the database into a BLP state machine.

        This bridges the formal model with the live implementation, allowing
        real-time verification of BLP properties against actual data.
        """
        from backend.models.database import get_sync_connection

        sm = cls()
        conn = get_sync_connection(user="noteagent", password="noteagent_secret")
        cursor = conn.cursor()

        # Load subjects (users with their roles)
        cursor.execute("""
            SELECT u.user_id, u.full_name, u.clearance_level, u.email,
                   ARRAY_AGG(r.role_name) AS roles
            FROM users u
            LEFT JOIN user_roles ur ON u.user_id = ur.user_id
            LEFT JOIN roles r ON ur.role_id = r.role_id
            GROUP BY u.user_id, u.full_name, u.clearance_level, u.email
        """)
        for row in cursor.fetchall():
            uid, name, clearance, email, roles = row
            roles_set = set(r for r in (roles or []) if r is not None)
            sm.add_subject(Subject(
                id=str(uid),
                name=name,
                clearance=SecurityLevel(clearance),
                roles=roles_set,
            ))

        # Load objects (distinct documents from chunks)
        cursor.execute("""
            SELECT DISTINCT document_name, security_level, owner_role
            FROM document_chunks
            ORDER BY security_level, document_name
        """)
        for i, row in enumerate(cursor.fetchall()):
            doc_name, sec_level, owner_role = row
            sm.add_object(Object(
                id=f"doc_{i}",
                name=doc_name,
                classification=SecurityLevel(sec_level),
                owner_role=owner_role,
            ))

        cursor.close()
        conn.close()
        return sm


def demo_blp():
    """Demonstrate the BLP state machine with AcmeCorp scenarios."""
    sm = BLPStateMachine()

    # Create subjects
    engineer = Subject("eng1", "David Kim", SecurityLevel.INTERNAL, {"engineer", "public_viewer"})
    hr_mgr = Subject("hr1", "Amanda Foster", SecurityLevel.CONFIDENTIAL, {"hr_manager", "public_viewer"})
    ceo = Subject("exec1", "Sarah Chen", SecurityLevel.EXECUTIVE, {"executive", "public_viewer"})
    intern = Subject("int1", "Alex Intern", SecurityLevel.PUBLIC, {"public_viewer"})

    for s in [engineer, hr_mgr, ceo, intern]:
        sm.add_subject(s)

    # Create objects
    public_doc = Object("pub1", "Onboarding Guide", SecurityLevel.PUBLIC, "public_viewer")
    eng_doc = Object("eng1", "Architecture Spec", SecurityLevel.INTERNAL, "engineer")
    salary_doc = Object("hr1", "Salary Bands", SecurityLevel.CONFIDENTIAL, "hr_manager")
    layoff_doc = Object("exec1", "Layoff Memo", SecurityLevel.EXECUTIVE, "executive")

    for o in [public_doc, eng_doc, salary_doc, layoff_doc]:
        sm.add_object(o)

    # Test access scenarios
    print("=" * 60)
    print("BLP State Machine — Access Control Demonstration")
    print("=" * 60)

    tests = [
        (intern, public_doc, "read", True),
        (intern, eng_doc, "read", False),
        (engineer, eng_doc, "read", True),
        (engineer, salary_doc, "read", False),
        (hr_mgr, salary_doc, "read", True),
        (hr_mgr, eng_doc, "read", False),   # RBAC blocks despite clearance
        (ceo, layoff_doc, "read", True),
        (engineer, layoff_doc, "read", False),
    ]

    for subject, obj, op, expected in tests:
        result = sm.attempt_access(subject.id, obj.id, op)
        status = "✅ GRANTED" if result.granted else "❌ DENIED"
        match = "✓" if result.granted == expected else "✗ UNEXPECTED"
        print(f"  {match} {subject.name} → {obj.name} ({op}): {status}")
        if not result.granted:
            print(f"      Reason: {result.reason}")

    print(f"\n{'=' * 60}")
    state = sm.verify_system_state()
    print(f"System State: {state}")
    print(f"Tranquility Property holds: {state['tranquility_holds']}")


if __name__ == "__main__":
    demo_blp()
