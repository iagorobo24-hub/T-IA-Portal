"""C1: fail-closed PLC/HMI software binding, without Siemens or hardware."""
import pytest

from cli_anything.tia.utils import binding
from cli_anything.tia.core.errors import NotFoundError, BindingAmbiguous, GateBlocked, ToolError
from cli_anything.tia.core.engine import OperationEngine
from cli_anything.tia import tia_cli
from cli_anything.tia.core import gates


PLC = {"name": "PLC_1", "type": "Plc", "softwarePath": "PLC_1/Software"}
PLC2 = {"name": "PLC_2", "type": "Plc", "softwarePath": "PLC_2/Software"}
HMI = {"name": "HMI_1", "type": "Hmi", "softwarePath": "HMI_1/Software"}

class FakeBackend:
    def __init__(self, devices=(), error=None):
        self.devices = list(devices)
        self.error = error
        self.calls = []
    def call_tool(self, name, args):
        self.calls.append((name, args))
        if name == "GetDevices":
            if self.error is not None:
                raise self.error
            return {"devices": self.devices}
        if name == "GetBlocks":
            raise AssertionError("GetBlocks must not run for an unverified software path")
        raise AssertionError("Unexpected tool: " + name)

class FakeCtx:
    def __init__(self, backend):
        self._backend = backend
        self.project = None
    def backend(self):
        return self._backend


@pytest.mark.parametrize("invalid,kind,devices", [
    ("PLC_9/Software", "plc", [PLC, PLC2]),
    ("HMI_1/Software", "plc", [PLC, HMI]),
    ("PLC_1/Software", "hmi", [PLC, HMI]),
    ("PLC_1/Software", "plc", [HMI]),
    ("PLC_1/Software", "plc", []),
    ("PLC_1/Software", "plc", [{"type": "Unknown", "softwarePath": "PLC_1/Software"}]),
    ("PLC_1/Software ", "plc", [PLC]),
    ("", "plc", [PLC]),
])
def test_explicit_must_be_exact_typed_device(invalid, kind, devices):
    fake = FakeBackend(devices)
    with pytest.raises(NotFoundError):
        binding.resolve(fake, explicit=invalid, kind=kind)
    # A malformed path is rejected before any backend call (even safer).
    expected = [] if not invalid or invalid != invalid.strip() else ["GetDevices"]
    assert [call[0] for call in fake.calls] == expected


def test_explicit_valid_with_two_plcs_and_hmi():
    fake = FakeBackend([PLC, PLC2, HMI])
    result = binding.resolve(fake, explicit="PLC_2/Software", kind="plc", plc="PLC_2")
    assert result["softwarePath"] == "PLC_2/Software"
    assert result["source"] == "explicit"
    assert len(fake.calls) == 1 and fake.calls[0][0] == "GetDevices"


@pytest.mark.parametrize("plc,path", [
    ("PLC_1", "PLC_10/Software"),
    ("PLC_1", "PLC_11/Software"),
])
def test_plc_name_must_not_match_a_prefix(plc,path):
    fake = FakeBackend([{"type": "Plc", "softwarePath": path}])
    with pytest.raises(NotFoundError):
        binding.resolve(fake, plc=plc, kind="plc")
    assert len(fake.calls) == 1


def test_explicit_plc_name_must_match_selection():
    fake = FakeBackend([PLC, PLC2])
    with pytest.raises(NotFoundError):
        binding.resolve(fake, explicit="PLC_2/Software", plc="PLC_1")
    assert len(fake.calls) == 1


def test_typed_hmi_only_never_auto_selects_hmi_as_plc():
    fake = FakeBackend([HMI])
    with pytest.raises(NotFoundError):
        binding.resolve(fake, kind="plc")
    assert len(fake.calls) == 1


def test_typed_kind_collision_is_ambiguous():
    fake = FakeBackend([PLC, {"type": "Hmi", "softwarePath": PLC["softwarePath"]}])
    with pytest.raises(BindingAmbiguous):
        binding.resolve(fake, explicit=PLC["softwarePath"], kind="plc")


@pytest.mark.parametrize("failure", [ToolError("offline"), TimeoutError("timed out"), ConnectionError("down")])
def test_backend_errors_fail_closed(failure):
    fake = FakeBackend([PLC], error=failure)
    with pytest.raises(NotFoundError):
        binding.resolve(fake, explicit=PLC["softwarePath"])
    assert len(fake.calls) == 1


def test_cli_explicit_does_not_set_session_on_invalid_target(monkeypatch):
    fake = FakeBackend([PLC])
    changed = []
    monkeypatch.setattr(tia_cli.session, "set_binding", lambda value,kind: changed.append((kind,value)))
    with pytest.raises(NotFoundError):
        tia_cli.ensure_software(FakeCtx(fake), explicit="PLC_9/Software")
    assert changed == []
    assert len(fake.calls) == 1


def test_cli_stale_session_binding_must_be_reverified(monkeypatch):
    fake = FakeBackend([PLC])
    changed = []
    monkeypatch.setattr(tia_cli.session, "get_binding", lambda kind: {"softwarePath": "PLC_9/Software"})
    monkeypatch.setattr(tia_cli.session, "set_binding", lambda value,kind: changed.append(value))
    tia_cli._BINDING_CACHE.clear()
    with pytest.raises(NotFoundError):
        tia_cli.ensure_software(FakeCtx(fake))
    assert not changed
    assert len(fake.calls) == 1


def test_cli_valid_explicit_binding_persists_only_after_validation(monkeypatch):
    fake = FakeBackend([PLC, PLC2])
    changed = []
    monkeypatch.setattr(tia_cli.session, "set_binding", lambda value,kind: changed.append(value))
    actual = tia_cli.ensure_software(FakeCtx(fake), explicit="PLC_1/Software")
    assert actual == "PLC_1/Software"
    assert changed and changed[-1]["softwarePath"] == actual
    assert len(fake.calls) == 1


def test_engine_rejects_wrong_explicit_before_any_block_reads():
    fake = FakeBackend([PLC])
    engine = OperationEngine(fake)
    with pytest.raises(NotFoundError):
        engine.inspect_project("fake-project.ap20", "PLC_9/Software")
    assert [name for name,args in fake.calls] == ["GetDevices"]


def test_engine_respects_multiple_devices_when_explicit_valid():
    fake = FakeBackend([PLC, PLC2])
    # Reject the first GetBlocks read deliberately, AFTER validated GetDevices.
    with pytest.raises(AssertionError, match="GetBlocks"):
        OperationEngine(fake).inspect_project("fake-project.ap20", "PLC_2/Software")
    assert [name for name,args in fake.calls] == ["GetDevices", "GetBlocks"]


def test_hardware_download_is_still_prohibited():
    with pytest.raises(GateBlocked):
        gates.enforce(tool="DownloadToPlc", level="danger", apply=True,
                      confirm_hardware=True, confirm_online=True, target="192.0.2.5")


def test_generic_call_rejects_unverified_raw_software_path():
    from click.testing import CliRunner
    import json
    args = ["--json", "--transport", "mock", "call", "GetBlocks", "--args",
            json.dumps({"softwarePath": "OtherPLC/Software"})]
    result = CliRunner().invoke(tia_cli.cli, args)
    assert result.exit_code == 1, result.output
    assert json.loads(result.output)["error"]["code"] == "TIA_NOT_FOUND"


def test_generic_call_accepts_valid_typed_path():
    from click.testing import CliRunner
    import json
    args = ["--json", "--transport", "mock", "call", "GetBlocks", "--args",
            json.dumps({"softwarePath": "PLC_1/Software"})]
    result = CliRunner().invoke(tia_cli.cli, args)
    assert result.exit_code == 0, result.output


def test_apply_raw_path_rejected_even_when_operator_supplies_apply(tmp_path):
    from click.testing import CliRunner
    import json
    proposal = tmp_path / "proposal.json"
    proposal.write_text(json.dumps({"schemaVersion": 1, "operations": [
        {"tool": "GetBlocks", "level": "read",
         "args": {"softwarePath": "OtherPLC/Software"}}
    ]}), encoding="utf8")
    result = CliRunner().invoke(tia_cli.cli,
                                ["--json", "--transport", "mock", "apply",
                                 str(proposal), "--apply"])
    assert result.exit_code == 1, result.output
    body = json.loads(result.output)
    assert body["data"]["status"] == "failed"
    assert body["data"]["operations"][0]["error"]["code"] == "TIA_NOT_FOUND"


@pytest.mark.parametrize("path,devices", [
    ("PLC_1/Software", [PLC, PLC2, HMI]),
    ("HMI_1/Software", [PLC, HMI]),
])
def test_generic_software_path_works_if_unique_typed(path, devices):
    fake = FakeBackend(devices)
    assert binding.validate_software_argument(fake, path) == path
    assert [x[0] for x in fake.calls] == ["GetDevices"]


def test_generic_software_path_rejects_type_collision():
    fake = FakeBackend([PLC, {"type": "Hmi", "softwarePath": "PLC_1/Software"}])
    with pytest.raises(BindingAmbiguous):
        binding.validate_software_argument(fake, "PLC_1/Software")


def test_generic_software_path_rejects_transport_failure():
    fake = FakeBackend([PLC], error=TimeoutError("no GetDevices"))
    with pytest.raises(NotFoundError):
        binding.validate_software_argument(fake, "PLC_1/Software")


def test_auto_rejects_untyped_text_even_if_it_looks_like_software():
    fake = FakeBackend([{"name": "Other", "note": "PLC_1/Software"}])
    with pytest.raises(NotFoundError):
        binding.resolve(fake, kind="plc")
    assert [x[0] for x in fake.calls] == ["GetDevices"]


def test_auto_rejects_conflicting_plc_hmi_identity():
    fake = FakeBackend([PLC, {"type": "Hmi", "softwarePath": "PLC_1/Software"}])
    with pytest.raises(BindingAmbiguous):
        binding.resolve(fake, kind="plc")


def test_generic_rejects_unknown_type_alias_on_same_path():
    fake = FakeBackend([PLC, {"type": "Unknown", "softwarePath": "PLC_1/Software"}])
    with pytest.raises(BindingAmbiguous):
        binding.validate_software_argument(fake, "PLC_1/Software")


# Real C# server: GetDevices has items (hardware), no softwarePath.
class RealMcpStub:
    def __init__(self, *, project_name="Factory", project_path="C:/projects/Factory.ap20",
                 info_name="PLC_1", doctor_connected=True, duplicate=False,
                 tree_project=None, fail_tool=None):
        self.project_name = project_name
        self.project_path = project_path
        self.info_name = info_name
        self.doctor_connected = doctor_connected
        self.duplicate = duplicate
        self.tree_project = tree_project
        self.fail_tool = fail_tool
        self.calls = []
    def call_tool(self, name, args):
        self.calls.append((name, args))
        if name == self.fail_tool:
            raise ToolError("tool unavailable")
        if name == "GetDevices":
            return {"items": [{"name": "Station_1", "attributes": []}],
                    "meta": {"success": True}}
        if name == "Doctor":
            return {"projectName": self.project_name,
                    "projectPath": self.project_path, "isConnected": self.doctor_connected}
        if name == "GetProjectTree":
            label = self.tree_project or self.project_name
            suffix = ("\n  PlcSoftware: " + self.info_name + " [PLC Program]") if self.duplicate else ""
            fence = chr(96) * 3
            return {"tree": fence + "\n" + label + "\n"
                    "Devices [Collection]\n"
                    "  PLC_1 [DeviceItem]\n"
                    "  PlcSoftware: " + self.info_name + " [PLC Program]" + suffix + "\n" + fence}
        if name == "GetSoftwareInfo":
            return {"name": self.info_name, "message": "Software info retrieved"}
        raise AssertionError("Unexpected tool: " + name)


def test_real_mcp_items_schema_valid_plc_path_and_project():
    fake = RealMcpStub()
    value = binding.resolve(fake, explicit="PLC_1", kind="plc", project="Factory")
    assert value["softwarePath"] == "PLC_1" and value["source"] == "explicit_verified_real"
    assert [n for n, _ in fake.calls] == ["GetDevices", "Doctor", "GetProjectTree", "GetSoftwareInfo"]


@pytest.mark.parametrize("kwargs", [
    {"project_name": "Other"},
    {"tree_project": "Other"},
    {"doctor_connected": False},
    {"info_name": "PLC_9"},
    {"duplicate": True},
])
def test_real_mcp_fail_closed_bad_identity(kwargs):
    fake = RealMcpStub(**kwargs)
    with pytest.raises(NotFoundError):
        binding.resolve(fake, explicit="PLC_1", kind="plc", project="Factory")


@pytest.mark.parametrize("fail_tool", ["GetDevices", "Doctor", "GetProjectTree", "GetSoftwareInfo"])
def test_real_mcp_fail_closed_on_missing_tool(fail_tool):
    fake = RealMcpStub(fail_tool=fail_tool)
    with pytest.raises(NotFoundError):
        binding.resolve(fake, explicit="PLC_1", kind="plc", project="Factory")


def test_real_mcp_fail_closed_wrong_full_project_path():
    fake = RealMcpStub()
    with pytest.raises(NotFoundError):
        binding.resolve(fake, explicit="PLC_1", kind="plc",
                        project="C:/projects/Other.ap20")


def test_real_mcp_no_auto_guessing_from_untyped_hardware():
    fake = RealMcpStub()
    with pytest.raises(NotFoundError):
        binding.resolve(fake, kind="plc", project="Factory")


def test_real_mcp_hmi_fails_closed_until_type_verifier_is_available():
    fake = RealMcpStub()
    with pytest.raises(NotFoundError):
        binding.resolve(fake, explicit="HMI_1/Software", kind="hmi", project="Factory")


def test_real_generic_call_checks_project_and_software():
    fake = RealMcpStub()
    assert binding.validate_software_argument(fake, "PLC_1", project="Factory") == "PLC_1"
    bad = RealMcpStub()
    with pytest.raises(NotFoundError):
        binding.validate_software_argument(bad, "PLC_1", project="WrongProject")


def test_real_mcp_accepts_pc_system_device_item_path():
    fake = RealMcpStub(info_name="PLC_1")
    value = binding.resolve(fake, explicit="PC-System_1/Software PLC_1", project="Factory")
    assert value["softwarePath"] == "PC-System_1/Software PLC_1"


def test_real_mcp_rejects_ambiguous_software_info():
    fake = RealMcpStub(info_name="PLC_10")
    with pytest.raises(NotFoundError):
        binding.resolve(fake, explicit="PLC_1", project="Factory")



def test_real_mcp_requires_operator_selected_project():
    fake = RealMcpStub()
    with pytest.raises(NotFoundError):
        binding.resolve(fake, explicit="PLC_1", kind="plc")


def test_real_generic_call_fails_without_selected_project():
    fake = RealMcpStub()
    with pytest.raises(NotFoundError):
        binding.validate_software_argument(fake, "PLC_1")
