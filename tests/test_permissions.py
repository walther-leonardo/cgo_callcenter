import unittest

from cgo_v2.permissions import Principal, allowed


class PermissionTests(unittest.TestCase):
    def test_viewer_sees_unit_aggregate_and_only_own_individual(self):
        viewer = Principal(3, "viewer", frozenset({"autos"}), agent_id=9)
        self.assertTrue(allowed(viewer, "aggregate", "autos"))
        self.assertTrue(allowed(viewer, "individual", "autos", subject_agent_id=9))
        self.assertFalse(allowed(viewer, "individual", "autos", subject_agent_id=10))
        self.assertFalse(allowed(viewer, "individual", "autos"))
        self.assertFalse(allowed(viewer, "export", "autos"))
        self.assertFalse(allowed(viewer, "aggregate", "motos"))
        self.assertFalse(allowed(Principal(4, "viewer", frozenset({"autos"})), "aggregate", "autos"))

    def test_supervisor_and_admin_are_unit_scoped(self):
        supervisor = Principal(2, "supervisor", frozenset({"motos"}))
        admin = Principal(1, "admin", frozenset({"autos"}))
        self.assertTrue(allowed(supervisor, "reductions", "motos"))
        self.assertTrue(allowed(supervisor, "export", "motos"))
        self.assertFalse(allowed(supervisor, "business_rules", "motos"))
        self.assertFalse(allowed(supervisor, "individual", "autos", subject_agent_id=1))
        self.assertTrue(allowed(admin, "business_rules", "autos"))
        self.assertTrue(allowed(admin, "users", "autos"))
        self.assertFalse(allowed(admin, "admins", "autos"))
        self.assertFalse(allowed(admin, "commission_adjustments", "autos"))
        self.assertFalse(allowed(admin, "schedules", "autos"))

    def test_confidential_technical_and_commission_actions_superadmin_only(self):
        superadmin = Principal(1, "superadmin", frozenset())
        for action in ("commission_policy", "commission_close",
                       "commission_adjustments", "integration_status", "schedules", "admins"):
            self.assertTrue(allowed(superadmin, action, "autos"))
            self.assertTrue(allowed(superadmin, action, "motos"))
        self.assertFalse(allowed(superadmin, "unknown", "autos"))
        self.assertFalse(allowed(superadmin, "aggregate", "unknown"))


if __name__ == "__main__":
    unittest.main()
