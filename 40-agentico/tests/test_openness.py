"""El adaptador real no inventa Openness y no lanza procesos si TIA no está."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from support import add_tag, compile_software, create_block, download_physical, download_plcsim
from tia_agentico.domain.errors import (
    CapabilityBlocked,
    PhysicalDownloadRefused,
    TiaToolFailed,
    TiaUnavailable,
)
from tia_agentico.infra.anchor import repository_root
from tia_agentico.infra.availability import (
    SIMULATION_SCRIPT,
    HostSnapshot,
    OpennessAvailability,
    assess,
)
from tia_agentico.infra.dispatch import TCPIP_VIRTUAL_INTERFACE, ScriptInvocation
from tia_agentico.infra.openness import ScriptedOpennessAdapter, powershell_runner
from tia_agentico.infra.portal import ExecutionContext, PortalResult


def _boom(*_args, **_kwargs):
    raise AssertionError("no se debía lanzar un proceso")


def test_this_host_reports_openness_unavailable(monkeypatch) -> None:
    monkeypatch.setattr(subprocess, "run", _boom)
    adapter = ScriptedOpennessAdapter(ExecutionContext(workspace_root=repository_root()))
    with pytest.raises(TiaUnavailable, match="no está disponible") as caught:
        adapter.execute(download_plcsim())
    assert "Siemens.Engineering.dll" in caught.value.message
    assert caught.value.code == "TIA_UNAVAILABLE"


def test_assess_names_each_missing_piece() -> None:
    result = assess(
        HostSnapshot(
            platform="linux",
            engineering_dll_present=False,
            powershell_present=False,
            simulation_script_present=False,
            tag_script_present=False,
        ),
    )
    assert result.available is False
    text = " ".join(result.reasons)
    assert "linux" in text
    assert "Siemens.Engineering.dll" in text
    assert SIMULATION_SCRIPT in text


def test_physical_download_is_refused_even_if_tia_is_present(monkeypatch) -> None:
    monkeypatch.setattr(subprocess, "run", _boom)
    adapter = ScriptedOpennessAdapter(
        ExecutionContext(workspace_root=repository_root()),
        availability=OpennessAvailability(True, ()),
    )
    with pytest.raises(PhysicalDownloadRefused, match="no descarga a un PLC físico"):
        adapter.execute(download_physical())


@pytest.mark.parametrize("builder", [create_block, compile_software])
def test_unproven_operations_do_not_call_a_runner(builder) -> None:
    called: list[object] = []

    def runner(invocation, context):
        called.append(invocation)
        return PortalResult("executed", "no", "test")

    adapter = ScriptedOpennessAdapter(
        ExecutionContext(workspace_root=repository_root()),
        availability=OpennessAvailability(True, ()),
        runner=runner,
    )
    with pytest.raises(CapabilityBlocked):
        adapter.execute(builder())
    assert called == []


def test_plcsim_plan_uses_the_existing_script_and_softbus_route() -> None:
    recorded = []

    def runner(invocation, context):
        recorded.append(invocation)
        return PortalResult("executed", "planificado", invocation.citation)

    context = ExecutionContext(
        workspace_root=repository_root(),
        project_file=Path("/tmp/DemoLine.ap20"),
        evidence_path=Path("/tmp/evidence.json"),
        output_path=Path("/tmp/acceptance.json"),
    )
    adapter = ScriptedOpennessAdapter(
        context,
        availability=OpennessAvailability(True, ()),
        runner=runner,
    )
    result = adapter.execute(download_plcsim())
    invocation = recorded[0]
    assert invocation.script_name == SIMULATION_SCRIPT
    arguments = invocation.arguments
    assert "-Run" in arguments
    assert "-AcknowledgeVirtualTarget" in arguments
    assert "-StartVirtualPlc" in arguments
    assert "-VirtualInterfacePattern" in arguments
    assert "PLCSIM" in arguments
    assert "-PlcSimInterface" not in arguments
    assert "Siemens.Engineering" not in " ".join(arguments)
    assert result.status == "executed"


def test_tcpip_plan_names_the_virtual_adapter_from_the_script() -> None:
    recorded = []

    def runner(invocation, context):
        recorded.append(invocation)
        return PortalResult("executed", "planificado", invocation.citation)

    context = ExecutionContext(
        workspace_root=repository_root(),
        project_file=Path("/tmp/DemoLine.ap20"),
        evidence_path=Path("/tmp/evidence.json"),
        output_path=Path("/tmp/acceptance.json"),
    )
    adapter = ScriptedOpennessAdapter(
        context,
        availability=OpennessAvailability(True, ()),
        runner=runner,
    )
    adapter.execute(download_plcsim(transport="tcpip-local", target_ipv4="192.168.0.20"))
    arguments = recorded[0].arguments
    assert "-PlcSimTransport" in arguments
    assert "tcpip-local" in arguments
    assert TCPIP_VIRTUAL_INTERFACE in arguments


def test_tag_plan_requires_the_existing_proposal_json() -> None:
    adapter = ScriptedOpennessAdapter(
        ExecutionContext(workspace_root=repository_root()),
        availability=OpennessAvailability(True, ()),
        runner=lambda invocation, context: PortalResult("executed", "no", "test"),
    )
    with pytest.raises(CapabilityBlocked, match="Invoke-TiaTagProposalApply.ps1"):
        adapter.execute(add_tag())


def test_tag_plan_forwards_apply_flags_without_inventing_a_tool() -> None:
    recorded = []

    def runner(invocation, context):
        recorded.append(invocation)
        return PortalResult("executed", "planificado", invocation.citation)

    context = ExecutionContext(
        workspace_root=repository_root(),
        project_file=Path("/tmp/DemoLine.ap20"),
        fixture_root=Path("/tmp/fixture"),
        tag_proposal_path=Path("/tmp/proposal.json"),
    )
    adapter = ScriptedOpennessAdapter(
        context,
        availability=OpennessAvailability(True, ()),
        runner=runner,
    )
    adapter.execute(add_tag())
    arguments = recorded[0].arguments
    assert recorded[0].script_name == "Invoke-TiaTagProposalApply.ps1"
    assert "-Apply" in arguments
    assert "-AcknowledgeWriteProfile" in arguments
    assert "-Profile" in arguments
    assert "write" in arguments
    assert "CreateTag" not in arguments
    assert "ImportPlcTagTable" not in arguments


def test_powershell_runner_stays_on_the_allowlist(tmp_path) -> None:
    scripts = tmp_path / "30-tools" / "scripts"
    scripts.mkdir(parents=True)
    script = scripts / SIMULATION_SCRIPT
    script.write_text("# vacío de prueba\n", encoding="utf-8")
    seen: dict[str, object] = {}

    def fake_run(argv, **kwargs):
        seen["argv"] = argv
        seen["kwargs"] = kwargs
        return subprocess.CompletedProcess(argv, 0, stdout="ok", stderr="")

    context = ExecutionContext(workspace_root=tmp_path)
    result = powershell_runner(
        ScriptInvocation(SIMULATION_SCRIPT, ("-Run",), "cita"),
        context,
        powershell="pwsh",
        run=fake_run,
    )
    argv = seen["argv"]
    assert isinstance(argv, list)
    assert argv[:4] == ["pwsh", "-NoProfile", "-File", str(script.resolve())]
    assert argv[-1] == "-Run"
    assert "shell" not in seen["kwargs"]
    assert result.status == "executed"

    with pytest.raises(TiaUnavailable):
        powershell_runner(
            ScriptInvocation("../evil.ps1", (), "no"),
            context,
            powershell="pwsh",
            run=fake_run,
        )


def test_powershell_runner_rejects_a_failing_script(tmp_path) -> None:
    scripts = tmp_path / "30-tools" / "scripts"
    scripts.mkdir(parents=True)
    (scripts / SIMULATION_SCRIPT).write_text("# vacío\n", encoding="utf-8")

    def fake_run(argv, **kwargs):
        return subprocess.CompletedProcess(argv, 2, stdout="", stderr="bloqueado")

    with pytest.raises(TiaToolFailed, match="código 2"):
        powershell_runner(
            ScriptInvocation(SIMULATION_SCRIPT, (), "cita"),
            ExecutionContext(workspace_root=tmp_path),
            powershell="pwsh",
            run=fake_run,
        )
