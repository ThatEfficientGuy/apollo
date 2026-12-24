//! Puts the icon into Apollo.exe, for the taskbar, the Start menu and Explorer.
//! The resource file is written here from brand/apollo.ico: no resource
//! compiler and no extra crate.

use std::path::PathBuf;

fn resource(kind: u16, name: u16, data: &[u8], out: &mut Vec<u8>) {
    while out.len() % 4 != 0 {
        out.push(0);
    }
    out.extend((data.len() as u32).to_le_bytes());
    out.extend(32u32.to_le_bytes()); // this header's length
    for id in [kind, name] {
        out.extend(0xFFFFu16.to_le_bytes());
        out.extend(id.to_le_bytes());
    }
    out.extend(0u32.to_le_bytes()); // data version
    out.extend(0x1010u16.to_le_bytes()); // moveable, pure
    out.extend(0u16.to_le_bytes()); // any language
    out.extend([0; 8]);
    out.extend(data);
}

fn main() {
    let ico = PathBuf::from(std::env::var("CARGO_MANIFEST_DIR").unwrap()).join("../../brand/apollo.ico");
    println!("cargo:rerun-if-changed={}", ico.display());
    println!("cargo:rerun-if-changed=build.rs");
    if std::env::var("CARGO_CFG_TARGET_ENV").as_deref() != Ok("msvc") {
        return;
    }
    let bytes = std::fs::read(&ico).expect("brand/apollo.ico");
    let count = u16::from_le_bytes([bytes[4], bytes[5]]);
    let mut out = Vec::new();
    resource(0, 0, &[], &mut out);
    // The group: the .ico's own list, with each picture's number at the end of
    // its line instead of its place in the file.
    let mut group = bytes[..6].to_vec();
    for n in 0..count as usize {
        let line = &bytes[6 + n * 16..][..16];
        let size = u32::from_le_bytes(line[8..12].try_into().unwrap()) as usize;
        let at = u32::from_le_bytes(line[12..16].try_into().unwrap()) as usize;
        resource(3, n as u16 + 1, &bytes[at..at + size], &mut out);
        group.extend(&line[..12]);
        group.extend((n as u16 + 1).to_le_bytes());
    }
    resource(14, 1, &group, &mut out);
    let res = PathBuf::from(std::env::var("OUT_DIR").unwrap()).join("apollo.res");
    std::fs::write(&res, out).unwrap();
    println!("cargo:rustc-link-arg-bins={}", res.display());
}
