#include <array>
#include <random>
#include <cstring>
#include <iostream>
#include <sstream>
#include <iomanip>
enum class quorum_type { pulse = 0 };
enum class hf { hf16_pulse = 16 };

struct crypto_hash {
    std::array<uint8_t, 32> data;
    explicit crypto_hash(const std::string& hex) {
        std::istringstream iss(hex);
        size_t i = 0;
        unsigned int byte;
        while (iss >> std::setw(2) >> std::hex >> byte) {
            if (i < data.size()) {
                data[i++] = static_cast<uint8_t>(byte);
                iss.get();
            }
        }
    }

    const uint8_t* bytes() const { return data.data(); }
};

std::mt19937_64 quorum_rng(hf hf_version, const crypto_hash& hash, quorum_type type) {
    std::array<uint32_t, (sizeof(crypto_hash) / sizeof(uint32_t)) + 1> src{};
    src[0] = static_cast<uint32_t>(type);
    std::memcpy(&src[1], hash.bytes(), sizeof(crypto_hash));
    std::seed_seq sequence(src.begin(), src.end());
    return std::mt19937_64(sequence);
}

uint64_t uniform_distribution_portable(std::mt19937_64& rng, uint64_t partition_index) {
    const uint64_t secureMax = rng.max() - rng.max() % partition_index;
    uint64_t x;
    do {
        x = rng();
    } while (x >= secureMax);
    return x / (secureMax / partition_index);
}

int main() {
    crypto_hash hash("8a6e13b2f066bf6c92f825f338bbcafe934eb5e7c12ee2ac2dff8391612333ae");
    for (int i = 210; i <= 300; ++i) {
        auto rng = quorum_rng(hf::hf16_pulse, hash, quorum_type::pulse);

        uint64_t val = uniform_distribution_portable(rng, i);
        std::cout << "Random value for partition index " << i << ": " << val << std::endl;
    }

    return 0;
}
