// Kutulardaki ürün resimleri ve kısa adlar. Burada olmayan ürün, koli resmiyle ve
// adının ilk sözcüğüyle gösterilir; yeni fabrika eklemek için bu dosya değişmek zorunda değil.
const BISIKLET = '<circle cx="6" cy="16" r="4"/><circle cx="18" cy="16" r="4"/><path d="M6 16l4-8h5l3 8M10 8l3 8H6M8 8h3M14 5h2l-1 3"/>';
const URUNLER = {
  "Masa": ["Masa", '<path d="M3 8h18M5 8v11M19 8v11"/>'],
  "Raf": ["Raf", '<path d="M4 4v16M20 4v16M4 9h16M4 16h16"/>'],
  "Sandalye": ["Sandalye", '<path d="M7 3v18M7 12h10v9M7 6h0"/>'],
  "Kitaplık": ["Kitaplık", '<path d="M4 3h16v18H4zM4 12h16M8 6v6M11 6v6M14 15v6M17 15v6"/>'],
  "Tişört": ["Tişört", '<path d="M8 4L3 8l3 3 2-1v10h8V10l2 1 3-3-5-4c-1 2-7 2-8 0z"/>'],
  "Pantolon": ["Pantolon", '<path d="M7 3h10l2 18h-5l-2-11-2 11H5z"/>'],
  "Gömlek": ["Gömlek", '<path d="M8 4L3 8l3 3 2-1v10h8V10l2 1 3-3-5-4-4 4zM12 8v12"/>'],
  "Ekmek": ["Ekmek", '<path d="M4 9c0-4 16-4 16 0 0 2-2 2-2 3v7H6v-7c0-1-2-1-2-3z"/>'],
  "Kek": ["Kek", '<path d="M6 12h12l-2 8H8zM5 12c0-4 3-3 4-6 4-2 6 0 6 2 3 0 4 2 4 4"/>'],
  "Kurabiye": ["Kurabiye", '<circle cx="12" cy="12" r="8"/><path d="M9 9h0M14 8h0M15 13h0M10 15h0"/>'],
  "Fren diski": ["Disk", '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="3"/>'],
  "Kapı menteşesi": ["Menteşe", '<path d="M4 5h6v14H4zM14 5h6v14h-6zM12 3v18"/>'],
  "Şasi braketi": ["Braket", '<path d="M5 4v15h15v-5H10V4z"/>'],
  "Egzoz flanşı": ["Flanş", '<path d="M12 4l8 8-8 8-8-8z"/><circle cx="12" cy="12" r="3"/>'],
  "Şehir bisikleti": ["Bisiklet", BISIKLET],
  "Dağ bisikleti": ["Bisiklet", BISIKLET],
  "Çocuk bisikleti": ["Bisiklet", BISIKLET],
  "Margarita": ["Margarita", '<path d="M12 21L3 6c5-4 13-4 18 0zM9 9h0M14 10h0M12 15h0"/>'],
  "Karışık": ["Karışık", '<path d="M12 21L3 6c5-4 13-4 18 0zM5 9c4-3 10-3 14 0M10 12h0M14 13h0"/>'],
  "Limonata": ["Limonata", '<path d="M6 8h12l-2 13H8zM12 8l3-5h3"/>'],
  "Gazoz": ["Gazoz", '<path d="M10 3h4v4l2 4v10H8V11l2-4z"/>'],
  "Meyve suyu": ["Meyve", '<path d="M6 7h12v14H6zM6 7l2-4h8l2 4M6 13h12"/>'],
};
const KOLI = '<path d="M4 8l8-4 8 4v9l-8 4-8-4zM4 8l8 4 8-4M12 12v9"/>';

export const kisaAd = (urun) => URUNLER[urun]?.[0] ?? urun.split(" ")[0];
export const resim = (urun) => `<svg viewBox="0 0 24 24" aria-hidden="true">${URUNLER[urun]?.[1] ?? KOLI}</svg>`;
