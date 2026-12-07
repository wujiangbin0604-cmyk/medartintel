import numpy as np
import pytest
from src.rl_agent.common import write,sha256
from src.rl_agent.data.evidence_cache import EvidenceCache


def test_cache_and_model_tampering_rejected(tmp_path):
    path=tmp_path/'evidence.npz'
    np.savez(path,heartbeat_id=np.array(['beat']),patient_group=np.array(['patient']),label=np.array([0]),tool_3=np.array([[np.nan,1,1,1,1,1,1]],np.float32))
    model=tmp_path/'model.bin';model.write_bytes(b'verified model')
    write(tmp_path/'manifest.json',{'cache_sha256':sha256(path),'checkpoint_hashes':{},'local_model_hashes':{'model.bin':sha256(model)}})
    c=EvidenceCache.load(tmp_path)
    assert c.available(0,3) and np.isnan(c.execute(0,3)[0])
    model.write_bytes(b'tampered model')
    with pytest.raises(ValueError,match='model manifest hash'):EvidenceCache.load(tmp_path)
