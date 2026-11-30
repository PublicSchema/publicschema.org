/**
 * System metadata registry.
 *
 * The authoritative list of systems comes from vocabulary.json
 * (system_mappings keys + same_standard_systems entries).
 * This registry provides display names, URLs, and review status.
 * If a system ID appears in the data but not here, it renders
 * with the raw ID as its name and no URL.
 */

import { loadVocabulary } from "./vocabulary";
import type { SystemMapping } from "./vocabulary";
// @ts-ignore - resolved by Vite alias
import systemMatchingsData from "@system-matchings";

export interface SystemMeta {
  name: string;
  url: string;
  description: string;
  reviewStatus: "unreviewed" | "reviewed";
  lastReviewed?: string;
  reviewedBy?: string;
}

export const systemRegistry: Record<string, SystemMeta> = {
  openspp: {
    name: "OpenSPP",
    url: "https://openspp.org",
    description: "Open-source social protection platform.",
    reviewStatus: "unreviewed",
  },
  openimis: {
    name: "openIMIS",
    url: "https://openimis.org",
    description: "Open-source insurance management information system.",
    reviewStatus: "unreviewed",
  },
  dci: {
    name: "DCI",
    url: "https://spdci.org",
    description: "Digital Convergence Initiative standard.",
    reviewStatus: "unreviewed",
  },
  fhir_r4: {
    name: "FHIR R4",
    url: "https://hl7.org/fhir/R4/",
    description: "HL7 Fast Healthcare Interoperability Resources, Release 4.",
    reviewStatus: "unreviewed",
  },
  dhis2: {
    name: "DHIS2",
    url: "https://dhis2.org",
    description: "Open-source health information management platform.",
    reviewStatus: "unreviewed",
  },
  opencrvs: {
    name: "OpenCRVS",
    url: "https://opencrvs.org",
    description: "Open-source civil registration and vital statistics platform.",
    reviewStatus: "unreviewed",
  },
  ocha_cod_ab: {
    name: "OCHA COD-AB",
    url: "https://cod.unocha.org/",
    description: "OCHA Common Operational Datasets for administrative boundaries.",
    reviewStatus: "unreviewed",
  },
  mosip: {
    name: "MOSIP",
    url: "https://mosip.io",
    description: "Modular Open Source Identity Platform.",
    reviewStatus: "unreviewed",
  },
  govstack_payments: {
    name: "GovStack Payments BB",
    url: "https://govstack.global/specifications/payments/",
    description: "GovStack Payments Building Block specification.",
    reviewStatus: "unreviewed",
  },
  fhir_r5: {
    name: "FHIR R5",
    url: "https://hl7.org/fhir/R5/",
    description: "HL7 Fast Healthcare Interoperability Resources, Release 5.",
    reviewStatus: "unreviewed",
  },
  semic: {
    name: "SEMIC Core Vocabularies",
    url: "https://interoperable-europe.ec.europa.eu/collection/semic-support-centre/core-vocabularies",
    description: "EU SEMIC Core Vocabularies (Core Person, Core Business, Core Location).",
    reviewStatus: "unreviewed",
  },
  dhs: {
    name: "DHS Recode 7",
    url: "https://dhsprogram.com",
    description: "Demographic and Health Surveys Program, Recode 7 standard recode.",
    reviewStatus: "unreviewed",
  },
  "dhs-8": {
    name: "DHS Recode 8",
    url: "https://dhsprogram.com",
    description: "Demographic and Health Surveys Program, Recode 8 standard recode.",
    reviewStatus: "unreviewed",
  },
  mics: {
    name: "MICS",
    url: "https://mics.unicef.org",
    description: "UNICEF Multiple Indicator Cluster Surveys.",
    reviewStatus: "unreviewed",
  },
  lsms_isa: {
    name: "LSMS-ISA",
    url: "https://www.worldbank.org/en/programs/lsms/initiatives/lsms-ISA",
    description: "World Bank Living Standards Measurement Study, Integrated Surveys on Agriculture.",
    reviewStatus: "unreviewed",
  },
  wg_es: {
    name: "Washington Group Extended Set",
    url: "https://www.washingtongroup-disability.com",
    description: "Washington Group on Disability Statistics, Extended Set on Functioning.",
    reviewStatus: "unreviewed",
  },
};

export function getSystemName(id: string): string {
  return systemRegistry[id]?.name ?? id;
}

export function getSystemMeta(id: string): SystemMeta {
  return systemRegistry[id] ?? {
    name: id,
    url: "",
    description: "",
    reviewStatus: "unreviewed" as const,
  };
}

export function isEnrichedMapping(mapping: unknown): mapping is SystemMapping {
  return (
    typeof mapping === "object" &&
    mapping !== null &&
    "values" in mapping &&
    Array.isArray(mapping.values)
  );
}

function countCodes(mapping: SystemMapping, directOnly = false): number {
  return new Set(
    mapping.values.filter((value) => !directOnly || value.maps_to !== null).map((value) => value.code),
  ).size;
}

export type MatchLevel = "exact" | "close" | "broad" | "narrow" | "related";

export interface ConceptMatch {
  v2_concept: string;
  external_entity: string;
  match: MatchLevel;
  external_source?: string;
  surface?: string;
  notes?: string;
}

export interface NoMatchEntry {
  v2_concept?: string;
  v2_vocabulary?: string;
  v2_property?: string;
  reason: string;
}

export interface StandardComparison {
  standard: string;
  publicschema_representation: string;
  external_representation: string;
  set_relation: string;
  notes?: string;
  external_source?: string;
}

export interface SystemMatching {
  system: string;
  system_version?: string;
  source_repository?: string;
  source_branch?: string;
  fhir_repository?: string;
  fhir_branch?: string;
  last_reviewed?: string;
  concept_matches: ConceptMatch[];
  no_match: NoMatchEntry[];
  standard_comparisons?: Record<string, StandardComparison>;
}

const systemMatchings = systemMatchingsData as Record<string, SystemMatching>;

export function getSystemMatching(id: string): SystemMatching | null {
  return systemMatchings[id] ?? null;
}

export function listSystemsWithMatching(): string[] {
  return Object.keys(systemMatchings);
}

export interface SystemVocabEntry {
  kind: "vocabulary" | "property";
  vocabId: string;
  vocabDefinition: string;
  relationship: "value_mapping" | "same_standard";
  vocabularyName?: string;
  mappedCount: number | null;
  totalSystemValues: number | null;
  unmappedCanonicalCount: number | null;
}

/**
 * Collect all system IDs from vocabulary data and build
 * per-system vocabulary entries.
 */
export function buildSystemIndex(): Record<string, SystemVocabEntry[]> {
  const vocab = loadVocabulary();
  const index: Record<string, SystemVocabEntry[]> = {};

  for (const [vocabKey, v] of Object.entries(vocab.vocabularies)) {
    if (v.system_mappings) {
      for (const [systemId, mapping] of Object.entries(v.system_mappings)) {
        if (!index[systemId]) index[systemId] = [];

        if (isEnrichedMapping(mapping)) {
          const mapped = countCodes(mapping, true);
          index[systemId].push({
            kind: "vocabulary",
            vocabId: vocabKey,
            vocabDefinition: v.definition.en?.slice(0, 100) || "",
            relationship: "value_mapping",
            vocabularyName: mapping.vocabulary_name,
            mappedCount: mapped,
            totalSystemValues: countCodes(mapping),
            unmappedCanonicalCount: mapping.unmapped_canonical?.length ?? 0,
          });
        } else {
          const count = Object.keys(mapping).length;
          index[systemId].push({
            kind: "vocabulary",
            vocabId: vocabKey,
            vocabDefinition: v.definition.en?.slice(0, 100) || "",
            relationship: "value_mapping",
            mappedCount: count,
            totalSystemValues: count,
            unmappedCanonicalCount: 0,
          });
        }
      }
    }

    if (v.same_standard_systems) {
      for (const systemId of v.same_standard_systems) {
        if (!index[systemId]) index[systemId] = [];
        // Skip if this system already has a value mapping for this vocab
        const existing = index[systemId].find((e) => e.vocabId === vocabKey);
        if (existing) continue;

        index[systemId].push({
          kind: "vocabulary",
          vocabId: vocabKey,
          vocabDefinition: v.definition.en?.slice(0, 100) || "",
          relationship: "same_standard",
          mappedCount: null,
          totalSystemValues: null,
          unmappedCanonicalCount: null,
        });
      }
    }
  }

  // Property-level system_mappings
  for (const p of Object.values(vocab.properties)) {
    if (p.system_mappings) {
      for (const [systemId, mapping] of Object.entries(p.system_mappings)) {
        if (!index[systemId]) index[systemId] = [];

        if (isEnrichedMapping(mapping)) {
          const mapped = countCodes(mapping, true);
          index[systemId].push({
            kind: "property",
            vocabId: p.id,
            vocabDefinition: p.definition.en?.slice(0, 100) || "",
            relationship: "value_mapping",
            vocabularyName: mapping.vocabulary_name,
            mappedCount: mapped,
            totalSystemValues: countCodes(mapping),
            unmappedCanonicalCount: mapping.unmapped_canonical?.length ?? 0,
          });
        }
      }
    }
  }

  // Warn about unregistered systems in dev
  if (import.meta.env?.DEV) {
    for (const systemId of Object.keys(index)) {
      if (!systemRegistry[systemId]) {
        console.warn(
          `[systems] System "${systemId}" found in vocabulary data but missing from systemRegistry in systems.ts`
        );
      }
    }
  }

  // Sort each system's vocabs alphabetically
  for (const entries of Object.values(index)) {
    entries.sort((a, b) => a.vocabId.localeCompare(b.vocabId));
  }

  return index;
}

const GITHUB_REPO = "https://github.com/PublicSchema/publicschema.org";

export function getIssueUrl(systemName: string): string {
  const title = encodeURIComponent(`Mapping review: ${systemName}`);
  const body = encodeURIComponent(
    `## System: ${systemName}\n\n` +
    `**Reviewed by:** (your name / organization)\n` +
    `**Date:** (today)\n\n` +
    `### Issues found\n\n` +
    `(Describe any incorrect mappings, missing values, or other problems)\n\n` +
    `### Confirmed correct\n\n` +
    `- [ ] I have reviewed all vocabulary mappings for ${systemName} and confirm the above are the only issues.`
  );
  return `${GITHUB_REPO}/issues/new?title=${title}&body=${body}`;
}
