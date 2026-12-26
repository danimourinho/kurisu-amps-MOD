// The cab: a convolution whose response can be exchanged while it plays.
//
// set() builds the new convolution on the host's worker thread and hands it over through an
// atomic pointer, so the audio thread never waits, allocates or frees. The new one first runs
// silently until it has heard as much as its response is long, then fades in.
#pragma once
#include "Convolver.hpp"
#include <atomic>

class Cab {
public:
    explicit Cab(float sampleRate) : fFade((int)(0.010f * sampleRate)) {}
    ~Cab() { delete fNow; delete fNext; delete fNew.load(); freeOld(); }

    // Not from the audio thread, and from one thread at a time.
    void set(const std::vector<float>& response)
    {
        freeOld();
        delete fNew.exchange(new Engine(response), std::memory_order_acq_rel);     // one that was never picked up
    }

    // n <= Convolver::B; in and out are different buffers. Only once a response has been set.
    void process(const float* in, float* out, int n)
    {
        if (fNext == nullptr) {
            fNext = fNew.exchange(nullptr, std::memory_order_acq_rel);
            fHeard = 0;
            if (fNow == nullptr) { fNow = fNext; fNext = nullptr; }
        }
        fNow->process(in, out, n);
        if (fNext == nullptr) return;

        float next[Convolver::B];
        fNext->process(in, next, n);
        for (int i = 0; i < n; ++i, ++fHeard)
            out[i] += (next[i] - out[i]) * std::max(0.0f, std::min(1.0f, (float)(fHeard - fNext->length) / (float)fFade));
        if (fHeard >= fNext->length + fFade) {
            retire(fNow);
            fNow = fNext; fNext = nullptr;
        }
    }

private:
    struct Engine : Convolver {
        explicit Engine(const std::vector<float>& response) : Convolver(response), length((int)response.size()) {}
        const int length;
        Engine* older = nullptr;
    };

    void retire(Engine* e)          // audio thread: leave it for the next set() to free
    {
        e->older = fOld.load(std::memory_order_relaxed);
        while (!fOld.compare_exchange_weak(e->older, e, std::memory_order_release, std::memory_order_relaxed)) {}
    }

    void freeOld()
    {
        Engine* e = fOld.exchange(nullptr, std::memory_order_acquire);
        while (e != nullptr) { Engine* const older = e->older; delete e; e = older; }
    }

    std::atomic<Engine*> fNew{ nullptr }, fOld{ nullptr };   // on their way in, and out
    Engine *fNow = nullptr, *fNext = nullptr;                // the audio thread's own
    const int fFade;
    int fHeard = 0;
};
