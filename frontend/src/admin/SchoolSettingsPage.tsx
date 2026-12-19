import { useEffect, useState, type ChangeEvent, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { authErrorKey } from "../auth/errors";
import { useSchool } from "../schools/SchoolContext";
import { NoSchool } from "../schools/SchoolScoped";
import { api, ApiError, type AssetKind, type SchoolRow } from "../shared/api";
import { contrast, deriveAccent } from "../shared/branding";
import { SpButton, SpCard, SpInput } from "../shared/primitives";
import { useTheme } from "../shared/theme";

const KINDS: { kind: AssetKind; limit: string }[] = [
  { kind: "logo", limit: "512 KB, 32-1024 px" },
  { kind: "favicon", limit: "128 KB, square, 16-512 px" },
  { kind: "sign_in_image", limit: "1.5 MB, 200-2400 px" },
];

function Image({ school, kind, version }: { school: SchoolRow; kind: AssetKind; version: string }) {
  const { t } = useTranslation();
  const [url, setUrl] = useState<string | null>(null);
  const has = school.assets.includes(kind);
  useEffect(() => {
    let made: string | null = null;
    let cancelled = false;
    if (has) {
      api.schools.assetUrl(school.id, kind).then((u) => {
        made = u;
        if (cancelled) URL.revokeObjectURL(u);
        else setUrl(u);
      }).catch(() => setUrl(null));
    } else {
      setUrl(null);
    }
    return () => {
      cancelled = true;
      if (made) URL.revokeObjectURL(made);
    };
  }, [school.id, kind, has, version]);
  if (!url) return <p>{t("admin.school.noImage")}</p>;
  return <img src={url} alt={t(`admin.school.kinds.${kind}`)} style={{ maxInlineSize: 200, maxBlockSize: 100, objectFit: "contain" }} />;
}

/** School settings (school admin; the owner in any school): name, Arabic on/off, brand colour with a live readable
 *  preview, and the logo, icon and sign-in image (PNG or WebP). */
export function SchoolSettingsPage() {
  const { current } = useSchool();
  if (!current) return <NoSchool />; // the owner's "All people": settings belong to one school
  // keyed by school: opening the page, or switching school, starts the form from THAT school's saved values
  return <SettingsForm key={current.id} school={current} />;
}

function SettingsForm({ school }: { school: SchoolRow }) {
  const { t } = useTranslation();
  const { myRoles, reload } = useSchool();
  const [theme] = useTheme();
  const [name, setName] = useState(school.name);
  const [arabic, setArabic] = useState(school.arabic_enabled);
  const [htmlBlocks, setHtmlBlocks] = useState(school.html_blocks_enabled !== false);
  const [colour, setColour] = useState(school.brand_color ?? "");
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [imageError, setImageError] = useState<string | null>(null);
  const [version, setVersion] = useState("0");

  const canEdit = myRoles.includes("school_admin");
  const validColour = /^#[0-9a-fA-F]{6}$/.test(colour);
  const accent = validColour ? deriveAccent(colour, theme) : null;

  async function save(e: FormEvent) {
    e.preventDefault();
    setSaved(false);
    setError(null);
    try {
      await api.schools.saveSettings(school.id, {
        name: name.trim(), arabic_enabled: arabic, html_blocks_enabled: htmlBlocks, brand_color: colour.trim() ? colour.trim() : null,
      });
      await reload();
      setSaved(true);
    } catch (err) {
      setError(err instanceof ApiError && err.status === 422 ? "admin.school.colourInvalid" : authErrorKey(err));
    }
  }

  async function upload(kind: AssetKind, e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setImageError(null);
    try {
      await api.schools.uploadAsset(school.id, kind, file);
      await reload();
      setVersion(String(Date.now()));
    } catch (err) {
      setImageError(err instanceof ApiError && (err.status === 422 || err.status === 413) ? "admin.school.imageRefused" : authErrorKey(err));
    }
  }

  async function remove(kind: AssetKind) {
    setImageError(null);
    try {
      await api.schools.deleteAsset(school.id, kind);
      await reload();
      setVersion(String(Date.now()));
    } catch (err) {
      setImageError(authErrorKey(err));
    }
  }

  return (
    <main style={{ maxInlineSize: 760, marginInline: "auto", padding: 24 }}>
      <h1>{t("admin.school.title")}</h1>
      <SpCard>
        <form onSubmit={save}>
          <div className="field">
            <label htmlFor="ss-name">{t("admin.schools.name")}</label>
            <SpInput id="ss-name" required disabled={!canEdit} value={name} onChange={(e) => setName(e.target.value)} />
          </div>
          <div className="field">
            <input id="ss-arabic" type="checkbox" checked={arabic} disabled={!canEdit} aria-describedby="ss-arabic-hint"
              onChange={(e) => setArabic(e.target.checked)} />{" "}
            <label htmlFor="ss-arabic">{t("admin.school.arabic")}</label>
            <br />
            <small id="ss-arabic-hint">{t("admin.school.arabicHint")}</small>
          </div>
          <div className="field">
            <input id="ss-html" type="checkbox" checked={htmlBlocks} disabled={!canEdit} aria-describedby="ss-html-hint"
              onChange={(e) => setHtmlBlocks(e.target.checked)} />{" "}
            <label htmlFor="ss-html">{t("admin.school.htmlBlocks")}</label>
            <br />
            <small id="ss-html-hint">{t("admin.school.htmlBlocksHint")}</small>
          </div>
          <div className="field">
            <label htmlFor="ss-colour">{t("admin.school.colour")}</label>
            <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
              <input type="color" aria-label={t("admin.school.colourPicker")} disabled={!canEdit}
                value={validColour ? colour.toLowerCase() : "#0e3a5f"} onChange={(e) => setColour(e.target.value)} />
              <SpInput id="ss-colour" dir="ltr" placeholder="#0e3a5f" disabled={!canEdit} value={colour}
                onChange={(e) => setColour(e.target.value)} />
            </div>
            <small>{t("admin.school.colourHint")}</small>
          </div>
          {accent && (
            <div role="group" aria-label={t("admin.school.preview")} style={{ marginBlock: 12 }}>
              <strong>{t("admin.school.preview")}</strong>
              <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap", marginBlockStart: 8 }}>
                <span style={{ background: accent.primary, color: accent.fg, padding: "8px 16px", borderRadius: 8, fontWeight: 600 }}>
                  {name || school.name}
                </span>
                <span data-testid="preview-button" style={{ background: accent.primary, color: accent.fg, padding: "9px 18px", borderRadius: 8, fontWeight: 600, border: `1px solid ${accent.primary}` }}>
                  {t("admin.school.previewButton")}
                </span>
                <span style={{ color: accent.focus, fontWeight: 600, textDecoration: "underline" }}>{t("admin.school.previewLink")}</span>
                <small data-testid="contrast">{t("admin.school.contrast", { ratio: contrast(accent.primary, accent.fg).toFixed(1) })}</small>
              </div>
              {accent.adjusted && <p role="status">{t("admin.school.adjusted", { colour: accent.primary })}</p>}
            </div>
          )}
          {error && <p role="alert" style={{ color: "var(--sp-danger)" }}>{t(error)}</p>}
          {saved && <p role="status">{t("account.saved")}</p>}
          {canEdit && <SpButton type="submit" disabled={Boolean(colour.trim()) && !validColour}>{t("account.save")}</SpButton>}
        </form>
      </SpCard>
      <h2>{t("admin.school.images")}</h2>
      <p>{t("admin.school.imagesHint")}</p>
      {imageError && <p role="alert" style={{ color: "var(--sp-danger)" }}>{t(imageError)}</p>}
      {KINDS.map(({ kind, limit }) => (
        <SpCard key={kind}>
          <h3>{t(`admin.school.kinds.${kind}`)}</h3>
          <Image school={school} kind={kind} version={version} />
          <small>{limit}</small>
          {canEdit && (
            <div style={{ display: "flex", gap: 8, alignItems: "center", marginBlockStart: 8 }}>
              <label className="sp-btn sp-btn--secondary" style={{ cursor: "pointer" }}>
                {t("admin.school.choose")}
                <input type="file" accept="image/png,image/webp" style={{ position: "absolute", opacity: 0, inlineSize: 1, blockSize: 1 }}
                  aria-label={t("admin.school.uploadNamed", { kind: t(`admin.school.kinds.${kind}`) })}
                  onChange={(e) => upload(kind, e)} />
              </label>
              {school.assets.includes(kind) && (
                <SpButton variant="tertiary" onClick={() => remove(kind)}
                  aria-label={t("admin.school.removeNamed", { kind: t(`admin.school.kinds.${kind}`) })}>
                  {t("admin.roles.remove")}
                </SpButton>
              )}
            </div>
          )}
        </SpCard>
      ))}
    </main>
  );
}
