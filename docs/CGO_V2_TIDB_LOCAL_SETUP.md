# TiDB local configuration under approved D79

The D79 collector/security suite passed simulated and bounded live validation on this laptop.
The owner already confirmed the local TiDB-only file. Do not repeat setup/authentication unless
the file changes or the integration actually fails. These instructions apply to a new installation.

On the current laptop create:

`C:\Users\walth\Documents\PythonProjects\cgo_callcenter_v2\.env.tidb-readonly`

For another installation the file may reside outside the checkout; pass its path explicitly.
This exact local filename is ignored by `.gitignore`; verify with `git check-ignore .env.tidb-readonly`.
Copy these assignments into the file and enter username/password **only in the local editor**:

```dotenv
TIDB_HOST=gateway01.us-west-2.prod.aws.tidbcloud.com
TIDB_PORT=4000
TIDB_DATABASE=citas_motos_v2
TIDB_USER=<existing TiDB username, entered locally>
TIDB_PASSWORD='<actual password, entered locally>'
TIDB_CA_PATH=C:/Users/walth/Documents/FlutterProjects/citas_motos_v2/isrgrootx1.pem
CGO_V2_TIDB_SOURCE_ENVIRONMENT=operational
CGO_V2_TIDB_ALLOW_ELEVATED_ACCOUNT=true
```

Use a single-line dotenv value; quote passwords that contain spaces or `#`. For embedded quote
characters use supported dotenv escaping rather than shell quoting. Do not paste the file into
chat, use shell command arguments for secrets, or copy the Citas Motos application `.env`.
Do not include JWT_SECRET_KEY, tokens or unrelated authentication values. The loader filters
allowlisted TiDB keys before parsing and disables environment interpolation.

`CGO_V2_TIDB_ALLOW_ELEVATED_ACCOUNT` defaults to false. Only the exact explicit value `true`
enables D79; malformed values are errors. Default mode still rejects root/excessive grants.
An independent dedicated SELECT-only account can replace root later by changing user/password
and setting the exception back to false; the collector architecture does not change.

TLS CA validation and hostname verification remain mandatory in either mode; no TLS bypass.
The stated CA must exist and match the server trust chain. Do not alter the certificate.

For a new installation, confirm only that the local file is ready (and its path if different).
Never send the password. Use bounded non-modifying connectivity/TLS/schema/index/EXPLAIN
and coverage checks when required to validate the new installation. No source DDL, DML, migrations,
privilege modifications or test writes are permitted. Records persist only in isolated CGO
SQLite when collection is explicitly performed; diagnostics retain sanitized aggregates only.

Residual risk accepted by D79: application-level read-only behavior does not provide database-
enforced write protection when root is used. The collector's execution boundary accepts exact
registered read/metadata statements and transaction control only; it is not arbitrary SQL.
This boundary protects the implemented integration, not other programs that possess the account.
