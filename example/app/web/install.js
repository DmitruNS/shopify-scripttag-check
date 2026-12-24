export async function onInstall(admin) {
  await admin.graphql(`
    mutation {
      scriptTagCreate(input: { src: "https://cdn.reviews-app.example/loader.js", displayScope: ONLINE_STORE }) {
        scriptTag { id }
        userErrors { field message }
      }
    }
  `);
}
