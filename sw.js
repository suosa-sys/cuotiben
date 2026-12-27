const CACHE_NAME = 'mistake-book-20261227215023';
const URLS_TO_CACHE = ["./", "./index.html", "./manifest.json", "https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-mml-chtml.js", "./03_Practice_HTML/%E8%80%83%E5%89%8D%E9%94%99%E9%A2%98%E9%87%8D%E5%81%9A%E5%8D%B7_20261205.html", "./03_Practice_HTML/%E8%80%83%E5%89%8D%E9%94%99%E9%A2%98%E9%87%8D%E5%81%9A%E5%8D%B7_20261206.html", "./03_Practice_HTML/%E8%80%83%E5%89%8D%E9%94%99%E9%A2%98%E9%87%8D%E5%81%9A%E5%8D%B7_20261212.html", "./03_Practice_HTML/%E8%80%83%E5%89%8D%E9%94%99%E9%A2%98%E9%87%8D%E5%81%9A%E5%8D%B7_20261213.html", "./03_Practice_HTML/%E8%80%83%E5%89%8D%E9%94%99%E9%A2%98%E9%87%8D%E5%81%9A%E5%8D%B7_20261219.html", "./03_Practice_HTML/%E8%80%83%E5%89%8D%E9%94%99%E9%A2%98%E9%87%8D%E5%81%9A%E5%8D%B7_20261227.html", "./03_Practice_HTML/%E8%80%83%E5%89%8D%E9%94%99%E9%A2%98%E9%87%8D%E5%81%9A%E5%8D%B7_%E5%85%A8%E9%83%A8%E5%BE%85%E5%A4%8D%E4%B9%A0%E6%B1%87%E6%80%BB.html", "./03_Practice_HTML/%E8%80%83%E5%89%8D%E9%94%99%E9%A2%98%E9%87%8D%E5%81%9A%E5%8D%B7_%E7%A7%91%E7%9B%AE_%E6%95%B0%E5%AD%A6.html", "./03_Practice_HTML/%E8%80%83%E5%89%8D%E9%94%99%E9%A2%98%E9%87%8D%E5%81%9A%E5%8D%B7_%E7%A7%91%E7%9B%AE_%E7%89%A9%E7%90%86.html", "./03_Practice_HTML/%E8%80%83%E5%89%8D%E9%94%99%E9%A2%98%E9%87%8D%E5%81%9A%E5%8D%B7_%E7%A7%91%E7%9B%AE_%E8%8B%B1%E8%AF%AD.html", "./03_Practice_HTML/%E8%80%83%E5%89%8D%E9%94%99%E9%A2%98%E9%87%8D%E5%81%9A%E5%8D%B7_%E7%A7%91%E7%9B%AE_%E8%AF%AD%E6%96%87.html", "./assets/20261205_physics_convex_lens_table.png", "./assets/20261206_math_q10_equilateral_handinhand.png", "./assets/20261206_math_q15_friendly_triangle.png", "./assets/20261206_math_q21_linear_func_iso.png", "./assets/20261213_math_q19_triangles.png", "./assets/20261213_math_q20_coords.png", "./assets/20261219_math_q3_p212.png", "./assets/20261219_math_q3_p216.png", "./assets/20261219_math_q5_p214.png", "./assets/20261227_math_q10_translate_area.png", "./assets/20261227_math_q12_rt_translate.png", "./assets/20261227_math_q13_grid_rotate.png", "./assets/20261227_math_q21_pie_chart.png", "./assets/20261227_math_q23_half_angle.png", "./assets/20261227_math_q6_translate_coord.png", "./assets/20261227_math_q8_point_jump.png", "./assets/20261227_phys_q5_rabbit_lens.png"];

self.addEventListener('install', event => {
    self.skipWaiting();
    event.waitUntil(
        caches.open(CACHE_NAME).then(cache => cache.addAll(URLS_TO_CACHE)).catch(() => {})
    );
});

self.addEventListener('activate', event => {
    event.waitUntil(
        caches.keys().then(keys => Promise.all(
            keys.filter(k => k !== CACHE_NAME).map(k => caches.delete(k))
        ))
    );
});

self.addEventListener('fetch', event => {
    if (event.request.method !== 'GET') return;
    event.respondWith(
        fetch(event.request)
            .then(resp => {
                const clone = resp.clone();
                caches.open(CACHE_NAME).then(cache => cache.put(event.request, clone)).catch(() => {});
                return resp;
            })
            .catch(() => caches.match(event.request))
    );
});
