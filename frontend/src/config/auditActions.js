// AUDIT_ACTIONS in backend/app/models/audit_log.py, as shown to admins.
export const AUDIT_ACTIONS = {
  role_changed: 'Role changed',
  account_deactivated: 'Account deactivated',
  account_reactivated: 'Account reactivated',
  account_deleted: 'Account deleted',
  password_reset_issued: 'Reset link created',
  password_reset_completed: 'Password reset',
  admin_created: 'Admin account created',
}
