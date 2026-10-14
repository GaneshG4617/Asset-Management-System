import { ACCESSORY_LABELS, ACCESSORY_NAMES, type AccessoryChecklist } from '../accessories';

/** Checkboxes for issuing or returning charger, bag, and mouse. */
export default function AccessoryFields({
  issued,
  prefix,
}: {
  /** Null means this assignment has no recorded checklist, so the return must not invent one. */
  issued?: AccessoryChecklist | null;
  prefix?: string;
}) {
  if (issued === null) {
    return (
      <p className="muted full">
        No accessory checklist was recorded when this asset was issued. This return will not invent one.
      </p>
    );
  }
  const baseline = issued ?? {};
  return (
    <div className="checkbox-row full">
      {ACCESSORY_NAMES.map((name) => (
        <label key={name}>
          <input name={name} type="checkbox" defaultChecked={Boolean(baseline[name])} />
          {prefix ? `${prefix} ` : ''}
          {ACCESSORY_LABELS[name]}
          {issued && baseline[name] === false ? ' (not issued)' : ''}
        </label>
      ))}
    </div>
  );
}
