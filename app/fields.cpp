#include "header.h"
#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API __attribute__((visibility("default")))
#endif

// Sample Princeton's 2D terrain fields at z=0. Their SDF is altitude minus height.
extern "C" API void sample_grid(int n, int seed, int dunes, float *out) {
    int mountains_i[] = {seed, 3, 0};
    float mountains_f[] = {-1, .006f, .022f, 10, 115, .007f, 2, -1.1f, -.9f, .01f, 8, 14};
    int ground_i[] = {seed, 0, dunes};
    float ground_f[] = {-1, .009f, 9, dunes ? 6.f : 18.f, 0, .018f, 2, 6, .025f, 12};
    for (int y=0; y<n; ++y) for (int x=0; x<n; ++x) {
        float3_nonbuiltin p(512.f*x/(n-1)-256, 512.f*y/(n-1)-256, 0);
        float a=0, b=0;
        if (!dunes) mountains(p, &a, mountains_i, mountains_f);
        ground(p, &b, nullptr, 0, ground_i, ground_f, nullptr, nullptr);
        out[y*n+x] = -a-b;
    }
}

// The Nature cave kernel scatters and warps a sampled signed-distance template.
// volume is z-major, in metres. Skip cells well above the surface.
extern "C" API void carve(int n, int layers, int seed, int resolution,
                          float *params, float *volume) {
    int meta[] = {seed, 2, 1, 1, resolution};
    for (int k=0; k<layers; ++k) for (int j=0; j<n; ++j) for (int i=0; i<n; ++i) {
        float &v = volume[(k*n+j)*n+i];
        if (v > 3 || v < -46) continue;
        float3_nonbuiltin p(2.f*i-256,2.f*j-256,2.f*k-32);
        caves(p, &v, meta, params, v);
    }
}
