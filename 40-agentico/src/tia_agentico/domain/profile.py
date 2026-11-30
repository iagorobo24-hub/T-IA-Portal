"""Identidad del perfil de atestación de este producto.

El motor que valida el JSON, canoniza los bytes y verifica ``ssh-keygen -Y``
vive en ``human_attestation`` (AutoCAD-Agentico, commit 2d53b75). Este módulo
solo nombra el perfil. No copia ese motor.

``profile_id`` no puede llevar barras: el motor real lo rechaza con
``^[a-z0-9][a-z0-9._-]{0,63}$``. La cadena con barras es el ``schema`` del
payload, igual que ``autocad-agentico/human-approval/v1`` en aquel paquete.
"""

from __future__ import annotations

ATTESTATION_PROFILE_ID = "tia-portal-agentico-human-approval"
ATTESTATION_SCHEMA = "tia-portal-agentico/human-approval/v1"
ATTESTATION_NAMESPACE = "tia-portal-agentico-human-approval-v1"
ATTESTATION_KIND = "proposal"
PHYSICAL_PLC_FIELD = "physical_plc"
