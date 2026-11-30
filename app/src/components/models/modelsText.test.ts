import { describe, expect, it } from "vitest";

import { shortGpuName, shortModelName } from "./modelsText";

describe("shortGpuName", () => {
  it.each([
    ["NVIDIA GeForce RTX 3060", "RTX 3060"],
    ["GeForce GTX 1660 SUPER", "GTX 1660 SUPER"],
    ["AMD Radeon RX 6700 XT", "RX 6700 XT"],
    ["Radeon RX 7600", "RX 7600"],
    ["Intel(R) Arc(TM) A770 Graphics", "Arc A770 Graphics"],
    // Sem um modelo reconhecível depois do prefixo, o nome fica inteiro.
    ["AMD Radeon(TM) Graphics", "AMD Radeon Graphics"],
    ["Radeon Teste", "Radeon Teste"],
  ])("%s vira %s", (name, short) => {
    expect(shortGpuName(name)).toBe(short);
  });
});

describe("shortModelName", () => {
  it("tira o .gguf e a quantização do fim", () => {
    expect(shortModelName("Qwen2.5-7B-Instruct-Q4_K_M.gguf", "Q4_K_M")).toBe("Qwen2.5-7B-Instruct");
    expect(shortModelName("gemma-2-9b-it.q8_0.gguf", "Q8_0")).toBe("gemma-2-9b-it");
  });

  it("mantém o nome quando a quantização não está no fim ou é desconhecida", () => {
    expect(shortModelName("Enorme-F16.gguf", "Q4_K_M")).toBe("Enorme-F16");
    expect(shortModelName("modelo.gguf", null)).toBe("modelo");
    expect(shortModelName("Q4_K_M.gguf", "Q4_K_M")).toBe("Q4_K_M");
  });
});
