interface SliderFieldProps {
  value: number;
  min: number;
  max: number;
  step?: number;
  onChange: (value: number) => void;
  disabled?: boolean;
  negative?: boolean;
  label?: string;
  suffix?: string;
}

export function SliderField({
  value,
  min,
  max,
  step = 1,
  onChange,
  disabled = false,
  negative = false,
  label,
  suffix = "",
}: SliderFieldProps) {
  const pct = max === min ? 0 : ((value - min) / (max - min)) * 100;
  const accent = negative ? "var(--vx-danger)" : "var(--vx-primary)";
  const track = "var(--vx-line)";

  return (
    <div className="relative">
      {label && (
        <div className="mb-1.5 flex items-center justify-between text-xs">
          <span className="font-medium text-slate-600 dark:text-slate-300">{label}</span>
          <span className="font-semibold tabular-nums text-ink-900">
            {value}
            {suffix}
          </span>
        </div>
      )}
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        aria-label={label ?? "Value"}
        aria-valuetext={`${value}${suffix}`}
        onChange={(e) => onChange(Number(e.target.value))}
        disabled={disabled}
        className={[
          "block h-5 w-full cursor-pointer touch-manipulation appearance-none rounded-full border-0 bg-transparent",
          disabled ? "cursor-not-allowed opacity-50" : "",
        ].join(" ")}
        style={{
          background: `linear-gradient(to right, ${accent} 0%, ${accent} ${pct}%, ${track} ${pct}%, ${track} 100%)`,
          height: "6px",
          marginTop: "7px",
          marginBottom: "7px",
        }}
      />
      <div className="mt-1.5 flex justify-between text-2xs text-slate-400 dark:text-slate-500">
        <span>{min}</span>
        <span>{max}</span>
      </div>
    </div>
  );
}
