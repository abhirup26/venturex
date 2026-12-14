interface SliderFieldProps {
  value: number;
  min: number;
  max: number;
  step?: number;
  onChange: (value: number) => void;
  disabled?: boolean;
  negative?: boolean;
}

export function SliderField({
  value,
  min,
  max,
  step = 1,
  onChange,
  disabled = false,
  negative = false,
}: SliderFieldProps) {
  return (
    <div className="relative">
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        disabled={disabled}
        className={[
          "block w-full cursor-pointer touch-manipulation",
          "pe-1 rounded-none border-0 bg-transparent",
          "appearance-none h-5",
          disabled ? "opacity-50 cursor-not-allowed" : "",
          negative ? "accent-rose-500" : "accent-blue-600",
        ].join(" ")}
        style={{
          background: `linear-gradient(to right, #3b82f6 0%, #3b82f6 ${((value - min) / (max - min)) * 100}%, #e2e8f0 ${((value - min) / (max - min)) * 100}%, #e2e8f0 100%)`,
        }}
      />
      <div className="flex justify-between text-2xs text-slate-400 mt-1">
        <span>{min}</span>
        <span>{max}</span>
      </div>
    </div>
  );
}
