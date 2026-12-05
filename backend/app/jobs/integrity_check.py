"""Stage6-F online integrity report; read-only business data scan."""
from contextlib import contextmanager
from io import BytesIO
from app.storage.canonical_backup import canonical, strict_json
from app.storage.maintenance import integrity
from app.domain.jobs import JobError

KIND="integrity_check"
COMMAND={"schema_version":1,"kind":KIND,"scope":"all"}


@contextmanager
def capture_integrity():
    with BytesIO(canonical(COMMAND)) as stream:
        yield stream


class IntegrityCheck:
    def __init__(self,state):
        self.state=state

    def prepare(self,stream):
        raw=stream.read(1025)
        if len(raw)>1024 or strict_json(raw,1024)!=COMMAND:
            raise JobError(422,"JOB_INVALID_INPUT","Invalid integrity request")
        return 1,None

    def run(self,plan,output,checkpoint):
        report=integrity(self.state.storage,state=self.state,checkpoint=checkpoint)
        # A completed report may describe failure/inconclusive. Job success is
        # successful report generation, not source integrity certification.
        output.write(canonical(report))
        checkpoint(1)
