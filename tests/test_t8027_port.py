import json
import plistlib
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import ibss_decrypt  # noqa: E402
import ipsw_manifest  # noqa: E402
import t8027_port  # noqa: E402


def identity(product="iPad8,5", board="0x08", target="J320AP", target_type="j320"):
    paths = {
        "iBSS": "Firmware/dfu/iBSS.j320.RELEASE.im4p",
        "iBEC": "Firmware/dfu/iBEC.j320.RELEASE.im4p",
        "DeviceTree": "Firmware/all_flash/DeviceTree.j320ap.im4p",
        "RestoreDeviceTree": "Firmware/all_flash/DeviceTree.j320ap.im4p",
        "KernelCache": "kernelcache.release.ipad8",
        "RestoreKernelCache": "kernelcache.release.ipad8",
        "RestoreRamDisk": "141-71962-030.dmg",
        "RestoreTrustCache": "Firmware/141-71962-030.dmg.trustcache",
        "RestoreSEP": "Firmware/all_flash/sep-firmware.j320.RELEASE.im4p",
        "SEP": "Firmware/all_flash/sep-firmware.j320.RELEASE.im4p",
        "OS": "141-96216-017.dmg.aea",
        "StaticTrustCache": "Firmware/141-96216-017.dmg.aea.trustcache",
        "Ap,SystemVolumeCanonicalMetadata": "Firmware/141-96216-017.dmg.aea.mtree",
        "SystemVolume": "Firmware/141-96216-017.dmg.aea.root_hash",
        "Cryptex1,AppOS": "141-72804-030.dmg",
        "Cryptex1,AppTrustCache": "Firmware/141-72804-030.dmg.trustcache",
        "Cryptex1,AppVolume": "Firmware/141-72804-030.dmg.root_hash",
        "Cryptex1,SystemOS": "141-96200-017.dmg.aea",
        "Cryptex1,SystemTrustCache": "Firmware/141-96200-017.dmg.aea.trustcache",
        "Cryptex1,SystemVolume": "Firmware/141-96200-017.dmg.aea.root_hash",
        "AOP": "Firmware/AOP/aopfw-ipad8aop.RELEASE.im4p",
        "GFX": "Firmware/agx/armfw_g11g.im4p",
        "ANE": "Firmware/ane/h11_ane_fw_pontus.im4p",
        "ISP": "Firmware/isp_bni/adc-petra-j3x.im4p",
        "AVE": "Firmware/ave/AppleAVE2FW_H11G.im4p",
        "SIO": "Firmware/SmartIOFirmware_ASCv2.im4p",
        "Multitouch": "Firmware/J320_Multitouch.im4p",
        "LLB": "Firmware/all_flash/LLB.j320.RELEASE.im4p",
        "iBoot": "Firmware/all_flash/iBoot.j320.RELEASE.im4p",
    }
    return {
        "Ap,ProductType": product,
        "ApBoardID": board,
        "ApChipID": "0x8027",
        "Ap,Target": target,
        "Ap,TargetType": target_type,
        "Info": {"Variant": "Customer Erase Install (IPSW)", "DeviceClass": "j320ap"},
        "Manifest": {key: {"Info": {"Path": path}} for key, path in paths.items()},
    }


def manifest(version, build, identity_entry):
    return {
        "ProductVersion": version,
        "ProductBuildVersion": build,
        "SupportedProductTypes": ["iPad8,5"],
        "BuildIdentities": [identity_entry],
    }


class ManifestTests(unittest.TestCase):
    def test_local_zip_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "fake.ipsw"
            payload = plistlib.dumps(manifest("17.7", "21H16", identity()))
            with zipfile.ZipFile(path, "w") as zf:
                zf.writestr("BuildManifest.plist", payload)
            self.assertEqual(ipsw_manifest.read_local_manifest(path), payload)

    def test_local_entry_reader(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "fake.ipsw"
            with zipfile.ZipFile(path, "w") as zf:
                zf.writestr("hello.bin", b"hello")
            self.assertEqual(ipsw_manifest.read_local_entry(path, "hello.bin"), b"hello")

    def test_identity_picks_erase_variant(self):
        erase = identity()
        upgrade = identity()
        upgrade["Info"]["Variant"] = "Customer Upgrade Install (IPSW)"
        data = {
            "ProductVersion": "17.7",
            "ProductBuildVersion": "21H16",
            "SupportedProductTypes": ["iPad8,5"],
            "BuildIdentities": [upgrade, erase],
        }
        found = ipsw_manifest.find_identity(data, "iPad8,5")
        self.assertEqual(found.variant, "Customer Erase Install (IPSW)")
        self.assertEqual(found.board_id, "0x08")


class KeyFileTests(unittest.TestCase):
    def test_ipad8_5_key_is_iv_plus_key(self):
        iv, key = ibss_decrypt.read_ibss_key(ROOT / "keys/iPad8,5.txt", "17.7")
        self.assertEqual(len(iv), 16)
        self.assertEqual(len(key), 32)


class DeviceTableTests(unittest.TestCase):
    def test_all_eight_models(self):
        self.assertEqual(set(t8027_port.DEVICES), set(t8027_port.SUPPORTED_PRODUCTS))

    def test_user_model_is_ipad8_5(self):
        model = t8027_port.DEVICES["iPad8,5"]
        self.assertEqual(model["board"], "J320AP")
        self.assertEqual(model["target_type"], "j320")
        self.assertEqual(model["ap_board_id"], 0x08)
        self.assertFalse(model["cellular"])
        self.assertIn("256GB", model["user_model"])

    def test_board_ids_are_unique(self):
        ids = {model["ap_board_id"] for model in t8027_port.DEVICES.values()}
        self.assertEqual(len(ids), 8)


def make_zips(tmp: Path, plan, base_manifest=None, target_manifest=None):
    target = tmp / "target.ipsw"
    base = tmp / "base.ipsw"
    target_paths = {e["source_path"] for e in plan["entries"] if e["source"] == "target"}
    base_paths = {"BuildManifest.plist", "unrelated.txt"}
    for e in plan["entries"]:
        if e["destination_path"]:
            base_paths.add(e["destination_path"])
    with zipfile.ZipFile(target, "w") as zf:
        for i, path in enumerate(sorted(target_paths)):
            zf.writestr(path, f"TARGET-{i}-{path}".encode())
        if target_manifest is not None:
            zf.writestr("BuildManifest.plist", plistlib.dumps(target_manifest))
    with zipfile.ZipFile(base, "w") as zf:
        for i, path in enumerate(sorted(base_paths)):
            if path == "BuildManifest.plist" and base_manifest is not None:
                continue
            zf.writestr(path, f"BASE-{i}-{path}".encode())
        if base_manifest is not None:
            zf.writestr("BuildManifest.plist", plistlib.dumps(base_manifest))
    return target, base


class HybridBuilderTests(unittest.TestCase):
    def setUp(self):
        self.target = manifest("17.7", "21H16", identity())
        self.base = manifest("26.7.3", "23H131", identity())
        self.plan = t8027_port.build_plan(
            "iPad8,5", self.target, self.base, allow_missing_keys=True
        )

    def test_dry_run_does_not_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            target, base = make_zips(tmp, self.plan)
            out = tmp / "hybrid.ipsw"
            result = t8027_port.build_hybrid_ipsw(
                self.plan, target, base, out, apply=False
            )
            self.assertFalse(result["written"])
            self.assertFalse(out.exists())
            self.assertTrue(result["replacements"])

    def test_rewrite_manifest_uses_target_paths_and_generated_ibec_digest(self):
        target_identity = identity()
        base_identity = identity()
        target_identity["Manifest"]["OS"] = {
            "Info": {"Path": "044-18018-018.dmg", "HashMethod": "sha2-384"},
            "Digest": b"target-os-digest",
        }
        base_identity["Manifest"]["OS"] = {
            "Info": {"Path": "141-96216-017.dmg.aea", "HashMethod": "sha2-384"},
            "Digest": b"base-os-digest",
        }
        target_identity["Manifest"]["iBEC"]["Digest"] = b"target-ibec-digest"
        base_identity["Manifest"]["iBEC"]["Digest"] = b"base-ibec-digest"
        target_identity["Manifest"]["iBSS"]["Digest"] = b"target-ibss-digest"
        base_identity["Manifest"]["iBSS"]["Digest"] = b"base-ibss-digest"
        target = manifest("17.7", "21H16", target_identity)
        base = manifest("26.7.3", "23H131", base_identity)
        plan = t8027_port.build_plan(
            "iPad8,5", target, base, allow_missing_keys=True
        )
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            target_zip, base_zip = make_zips(
                tmp, plan, base_manifest=base, target_manifest=target
            )
            ibec = tmp / "iBEC.im4p"
            ibec.write_bytes(b"GENERATED-IBEC")
            out = tmp / "hybrid.ipsw"
            result = t8027_port.build_hybrid_ipsw(
                plan, target_zip, base_zip, out,
                ibec=ibec, apply=True, rewrite_manifest=True,
            )
            self.assertTrue(result["manifest_rewritten"])
            with zipfile.ZipFile(out) as zf:
                names = set(zf.namelist())
                self.assertIn("044-18018-018.dmg", names)
                self.assertIn("141-96216-017.dmg.aea", names)
                self.assertTrue(
                    zf.read("044-18018-018.dmg").startswith(b"TARGET-")
                )
                self.assertTrue(
                    zf.read("141-96216-017.dmg.aea").startswith(b"BASE-")
                )
                loaded = plistlib.loads(zf.read("BuildManifest.plist"))
                selected = loaded["BuildIdentities"][0]["Manifest"]
                self.assertEqual(selected["OS"]["Info"]["Path"], "044-18018-018.dmg")
                self.assertEqual(selected["OS"]["Digest"], b"target-os-digest")
                self.assertEqual(
                    selected["iBEC"]["Digest"],
                    __import__("hashlib").sha384(b"GENERATED-IBEC").digest(),
                )
                self.assertEqual(
                    selected["iBSS"]["Digest"], base_identity["Manifest"]["iBSS"]["Digest"]
                )

    def test_build_replaces_target_and_keeps_base(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            target, base = make_zips(tmp, self.plan)
            ibec = tmp / "iBSS.patch"
            ibec.write_bytes(b"PATCHED-IBEC")
            out = tmp / "hybrid.ipsw"
            result = t8027_port.build_hybrid_ipsw(
                self.plan, target, base, out, ibec=ibec, apply=True
            )
            self.assertTrue(result["written"])
            with zipfile.ZipFile(out) as zf:
                self.assertIn("BuildManifest.plist", zf.namelist())
                self.assertEqual(
                    zf.read("Firmware/dfu/iBEC.j320.RELEASE.im4p"),
                    b"PATCHED-IBEC",
                )
                sep_name = "Firmware/all_flash/sep-firmware.j320.RELEASE.im4p"
                with zipfile.ZipFile(base) as bz:
                    self.assertEqual(zf.read(sep_name), bz.read(sep_name))
                self.assertIn("unrelated.txt", zf.namelist())

class PlanTests(unittest.TestCase):
    def setUp(self):
        self.target = manifest("17.7", "21H16", identity())
        self.base = manifest("26.7.3", "23H131", identity())

    def test_plan_replaces_target_and_keeps_sep(self):
        plan = t8027_port.build_plan(
            "iPad8,5", self.target, self.base, allow_missing_keys=True
        )
        entries = {e["key"]: e for e in plan["entries"]}
        self.assertEqual(entries["OS"]["source"], "target")
        self.assertEqual(entries["OS"]["destination_path"], "141-96216-017.dmg.aea")
        self.assertEqual(entries["SEP"]["source"], "base")
        self.assertEqual(entries["iBSS"]["destination_path"], None)
        self.assertEqual(entries["iBEC"]["source"], "generated")
        self.assertEqual(plan["checks"]["board_matches"], True)

    def test_board_mismatch_fails(self):
        bad = identity(board="0x0A", target="J321AP", target_type="j321")
        with self.assertRaises(ipsw_manifest.ManifestError):
            t8027_port.build_plan(
                "iPad8,5", manifest("17.7", "21H16", bad), self.base,
                allow_missing_keys=True,
            )

    def test_missing_component_fails(self):
        broken = identity()
        del broken["Manifest"]["SIO"]
        with self.assertRaises(ipsw_manifest.ManifestError):
            t8027_port.build_plan(
                "iPad8,5", manifest("17.7", "21H16", broken), self.base,
                allow_missing_keys=True,
            )

    def test_key_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            keyfile = Path(tmp) / "iPad8,5.txt"
            keyfile.write_text("ibss-17.7: " + "a" * 64 + "\n")
            plan = t8027_port.build_plan(
                "iPad8,5", self.target, self.base, keys_dir=Path(tmp)
            )
            self.assertEqual(plan["key"]["present"], True)

    def test_repo_has_ipad8_5_17_7_key(self):
        plan = t8027_port.build_plan(
            "iPad8,5", self.target, self.base, keys_dir=ROOT / "keys"
        )
        self.assertEqual(plan["key"]["present"], True)

    def test_missing_key_fails_without_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ipsw_manifest.ManifestError):
                t8027_port.build_plan(
                    "iPad8,5", self.target, self.base, keys_dir=Path(tmp)
                )

    def test_validate_boot_dir_needs_ibec_and_ibss_patch(self):
        plan = t8027_port.build_plan(
            "iPad8,5", self.target, self.base, allow_missing_keys=True
        )
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            result = t8027_port.validate_plan(plan, boot_dir=tmp)
            self.assertFalse(result["ok"])
            self.assertIn("iBSS.patch", " ".join(result["missing"]))
            (tmp / "iBSS.patch").write_bytes(b"patch")
            result = t8027_port.validate_plan(plan, boot_dir=tmp)
            self.assertFalse(result["ok"])
            self.assertIn("iBEC.im4p", " ".join(result["missing"]))
            (tmp / "iBEC.im4p").write_bytes(b"ibec")
            result = t8027_port.validate_plan(plan, boot_dir=tmp)
            self.assertTrue(result["ok"])

    def test_validate_plan_without_zips(self):
        plan = t8027_port.build_plan(
            "iPad8,5", self.target, self.base, allow_missing_keys=True
        )
        result = t8027_port.validate_plan(plan)
        self.assertTrue(result["ok"])
        self.assertEqual(result["missing"], [])


if __name__ == "__main__":
    unittest.main()

