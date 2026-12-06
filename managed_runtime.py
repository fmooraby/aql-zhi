"""Managed cleanup class extracted unchanged from the frozen R1 launcher."""
from contracts import require
from runtime import Runtime, save

class ManagedRuntime(Runtime):
    """Record cleanup separately before intellectual result publication."""
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs); self.close_attempted=False; self.close_verified=None
    def close(self):
        require(not self.close_attempted,'cleanup already attempted; no retry')
        self.close_attempted=True
        error=None
        try:
            self.close_verified=super().close() is True
            return self.close_verified
        except BaseException as exc:
            error=str(exc) or type(exc).__name__
            self.close_verified=False
            raise
        finally:
            save(self.d/'launch-cleanup.json',dict(cleanup_verified=self.close_verified,uncertain=self.uncertain,marker_present=self.lease.marker.exists(),error=error))
