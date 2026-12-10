"""The latest RL runtime must not treat a V6-only dependency environment as ready."""
from importlib.metadata import PackageNotFoundError
from unittest.mock import patch
from deploy.local import dependencies_ready


def versions(gymnasium):
    def get(name):
        if name=='gymnasium':
            if gymnasium is None:raise PackageNotFoundError(name)
            return gymnasium
        return {'scikit-learn':'1.9.1','torch':'2.14.1+cpu'}.get(name,'1.0')
    return get


def test_launcher_rejects_v6_environment_missing_gymnasium():
    with patch('deploy.local.importlib.metadata.version',side_effect=versions(None)):
        assert dependencies_ready() is False


def test_launcher_rejects_incompatible_gymnasium_version():
    with patch('deploy.local.importlib.metadata.version',side_effect=versions('1.3.0')):
        assert dependencies_ready() is False


def test_launcher_accepts_pinned_gymnasium_runtime():
    with patch('deploy.local.importlib.metadata.version',side_effect=versions('1.4.0')):
        assert dependencies_ready() is True
