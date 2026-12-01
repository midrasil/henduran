import { describe, expect, it } from "vitest";

import type { NpcCard } from "../../../api/diary";
import { fold, highlightParts, makeNamer, matches } from "./diaryText";

const card = (id: number, patch: Partial<NpcCard>): NpcCard =>
  ({ id, name: null, alias: null, article: "o", origin_scene_number: null, ...patch }) as NpcCard;

describe("nome desconhecido", () => {
  it("identificador em minúscula, reserva 'desconhecido' e ' · Cena N' só quando ainda repete", () => {
    const cards = [
      card(1, { alias: "Homem de capa cinzenta", origin_scene_number: 2 }),
      card(2, { alias: "homem de capa cinzenta", origin_scene_number: 3 }),
      card(3, { alias: null, article: "a" }),
      card(4, { name: "Osvaldo", alias: "homem de capa cinzenta", origin_scene_number: 1 }),
      card(5, { alias: "jovem pastora", article: "a" }),
    ];
    const n = makeNamer(cards);
    expect(n.label(cards[0]!)).toBe("homem de capa cinzenta · Cena 2");
    expect(n.label(cards[1]!)).toBe("homem de capa cinzenta · Cena 3");
    expect(n.label(cards[2]!)).toBe("desconhecido");
    expect(n.label(cards[3]!)).toBe("Osvaldo");
    expect(n.known(cards[3]!)).toBe(true);
    expect(n.known(cards[4]!)).toBe(false);
    expect(n.of(cards[4]!)).toBe("da jovem pastora");
    expect(n.of(cards[3]!)).toBe("de Osvaldo");
    expect(n.withArticle(cards[4]!)).toBe("a jovem pastora");
    expect(n.a11y(cards[4]!)).toBe("jovem pastora (nome desconhecido)");
  });
});

describe("busca", () => {
  it("ignora acentos e maiúsculas e destaca o trecho original", () => {
    expect(fold("Pastora Ação")).toBe("pastora acao");
    expect(matches("Ação no cais", "acao")).toBe(true);
    expect(matches("Ação no cais", "")).toBe(false);
    expect(highlightParts("A Garça e a garça", "garca")).toEqual([
      { text: "A ", hit: false },
      { text: "Garça", hit: true },
      { text: " e a ", hit: false },
      { text: "garça", hit: true },
    ]);
  });
});
