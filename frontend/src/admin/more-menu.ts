import { fireEvent, screen } from "@testing-library/react";

/** Open a row's "More" menu and choose an item (test helper). */
export async function chooseFromMore(person: string, itemName: string): Promise<void> {
  fireEvent.click(await screen.findByRole("button", { name: `More actions for ${person}` }));
  fireEvent.click(await screen.findByRole("menuitem", { name: itemName }));
}
