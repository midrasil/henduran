import type { NameFound } from "../../api/journeyScreen";
import { PixelIcon } from "../../ui";

/** "Nessa (a jovem pastora)": o nome descoberto e o identificador que a personagem usava antes. */
export function nameFoundText(found: Pick<NameFound, "name" | "alias" | "article">): string {
  const alias = (found.alias?.trim() || "desconhecido").toLowerCase();
  return `${found.name} (${found.article === "a" ? "a" : "o"} ${alias})`;
}

/**
 * Linha abaixo do trecho que mostrou o nome (09, item 2.9): "Ilsa descobriu um nome: **Nessa**
 * (a jovem pastora)", com "ver no diário", que abre a ficha do NPC. Marcação fixa, sem animação; o
 * anúncio ao leitor de tela fica na região viva da tela.
 */
export function NameFoundLine({ found, characterName, onOpen }: { found: NameFound; characterName: string; onOpen: (npcId: number) => void }) {
  const alias = (found.alias?.trim() || "desconhecido").toLowerCase();
  return (
    <p className="nfline" data-name-found={found.npc_id}>
      <PixelIcon name="diary" />
      <span>
        {characterName} descobriu um nome: <b>{found.name}</b> ({found.article === "a" ? "a" : "o"} {alias})
      </span>
      <button type="button" className="nfline__link" onClick={() => onOpen(found.npc_id)}>
        ver no diário<span className="visually-hidden">: {found.name}</span>
      </button>
    </p>
  );
}
