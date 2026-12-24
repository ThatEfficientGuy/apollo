//! How much memory the graphics card has: it decides which model fits.

use std::sync::OnceLock;

use windows::Win32::Graphics::Dxgi::{CreateDXGIFactory1, DXGI_ADAPTER_FLAG_SOFTWARE, IDXGIFactory1};

/// The memory of its own of the biggest card, in bytes. A card that shares
/// the PC's memory tells a few hundred megabytes; None when Windows does not
/// tell.
pub fn memory() -> Option<u64> {
    static KNOWN: OnceLock<Option<u64>> = OnceLock::new();
    *KNOWN.get_or_init(asked)
}

fn asked() -> Option<u64> {
    // SAFETY: plain queries; the factory and the adapters free themselves.
    unsafe {
        let factory: IDXGIFactory1 = CreateDXGIFactory1().ok()?;
        let mut most = None;
        for n in 0..16 {
            let Ok(adapter) = factory.EnumAdapters1(n) else { break };
            let Ok(about) = adapter.GetDesc1() else { continue };
            if about.Flags & DXGI_ADAPTER_FLAG_SOFTWARE.0 as u32 == 0 {
                most = most.max(Some(about.DedicatedVideoMemory as u64));
            }
        }
        most
    }
}

#[cfg(test)]
mod tests {
    #[test]
    fn windows_tells_a_plausible_size_or_nothing() {
        let told = super::memory();
        println!("graphics memory: {told:?}");
        assert!(told.is_none_or(|m| m < 1 << 40));
    }
}
