import { fireEvent, render, screen } from "@tests/setup/test-utils";
import userEvent from "@testing-library/user-event";

import SkilllayerBusinessTypePicker from "@/sections/skilllayer/SkilllayerBusinessTypePicker";
import type { BusinessType } from "@/lib/trustPacket/suggestionFloor.interfaces";

interface Props {
  selected?: BusinessType[];
  isAdmin?: boolean;
  isSaving?: boolean;
  saveError?: string | null;
}

function renderPicker(props: Props = {}) {
  const onSave = jest.fn();
  const utils = render(
    <SkilllayerBusinessTypePicker
      selected={props.selected ?? []}
      isAdmin={props.isAdmin ?? true}
      isSaving={props.isSaving ?? false}
      saveError={props.saveError ?? null}
      onSave={onSave}
    />
  );
  return { onSave, ...utils };
}

describe("SkilllayerBusinessTypePicker", () => {
  it("shows a non-admin reviewer what happens once an admin sets the type (T2)", () => {
    renderPicker({ isAdmin: false });
    expect(screen.getByText("No business type set yet")).toBeInTheDocument();
    expect(
      screen.getByText(/suggested skills appear here grouped into decision/i)
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /Ask an admin to set it/ })
    ).toBeInTheDocument();
  });

  it("toggles a business type and saves the selection", () => {
    const { onSave } = renderPicker({ selected: [] });
    const ecommerce = screen.getByRole("checkbox", { name: /E-commerce/ });
    expect(ecommerce).not.toBeChecked();
    fireEvent.click(ecommerce);
    expect(ecommerce).toBeChecked();

    fireEvent.click(
      screen.getByRole("button", { name: "Save and suggest skills" })
    );
    expect(onSave).toHaveBeenCalledWith(["ecommerce"]);
  });

  it("offers the eng/support vertical and saves it", () => {
    const { onSave } = renderPicker({ selected: [] });
    const engSupport = screen.getByRole("checkbox", {
      name: /Engineering & Support/,
    });
    expect(engSupport).not.toBeChecked();
    fireEvent.click(engSupport);
    expect(engSupport).toBeChecked();

    fireEvent.click(
      screen.getByRole("button", { name: "Save and suggest skills" })
    );
    expect(onSave).toHaveBeenCalledWith(["eng_support"]);
  });

  it("disables Save until at least one type is picked", () => {
    renderPicker({ selected: [] });
    expect(
      screen.getByRole("button", { name: "Save and suggest skills" })
    ).toBeDisabled();
  });

  it("announces a save error and ties it to the Save button (T3)", () => {
    renderPicker({ selected: ["ecommerce"], saveError: "Could not save type" });
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("Could not save type");
    expect(
      screen.getByRole("button", { name: "Save and suggest skills" })
    ).toHaveAttribute("aria-describedby", "business-type-save-error");
  });

  it("disables the toggles while a save is in flight (T6)", () => {
    renderPicker({ selected: ["ecommerce"], isSaving: true });
    expect(screen.getByRole("checkbox", { name: /E-commerce/ })).toBeDisabled();
    expect(
      screen.getByRole("button", { name: "Saving business type" })
    ).toBeDisabled();
  });

  it("resyncs the draft when the saved value changes from the parent (T6)", () => {
    const { rerender } = renderPicker({ selected: [] });
    expect(screen.getByRole("checkbox", { name: /SaaS/ })).not.toBeChecked();

    rerender(
      <SkilllayerBusinessTypePicker
        selected={["saas"]}
        isAdmin
        isSaving={false}
        saveError={null}
        onSave={jest.fn()}
      />
    );
    expect(screen.getByRole("checkbox", { name: /SaaS/ })).toBeChecked();
  });

  it("toggles via keyboard with a visible focus ring (T25)", async () => {
    const user = userEvent.setup();
    renderPicker({ selected: [] });
    const ecommerce = screen.getByRole("checkbox", { name: /E-commerce/ });
    expect(ecommerce).toHaveAttribute("aria-checked", "false");
    expect(ecommerce.className).toContain("focus-visible:outline");

    ecommerce.focus();
    expect(ecommerce).toHaveFocus();
    await user.keyboard("{ }");
    expect(ecommerce).toHaveAttribute("aria-checked", "true");
  });
});
