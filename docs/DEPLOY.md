# Putting JobRadar online

This puts one private copy on [Fly.io](https://fly.io), behind a password. Fly lists
the size used here at $3.69 a month plus $0.15 for the disk. Its free plan includes $5
of use a month once a card is added. Check [current prices](https://docs.fly.io/about/pricing) first.

Run these from the project folder, one at a time.

1. Install Fly's command-line tool, then close and reopen the terminal.

   ```
   winget install Fly-io.flyctl
   ```

2. Create an account, or use `fly auth login` if you have one.

   ```
   fly auth signup
   ```

3. Reserve the name. If it is taken, pick another and change it in both places in `fly.toml`.

   ```
   fly apps create jobradar-sharad101
   ```

4. Set the password: at least 20 characters, not used anywhere else, saved in a password
   manager. `Read-Host` keeps it out of your terminal history.

   ```
   fly secrets set "JOBRADAR_PASSWORD=$(Read-Host 'Password')"
   ```

5. Build and start it. Fly builds the container on its own servers.

   ```
   fly deploy --ha=false
   ```

6. Upload your private skills file, then restart so it is read.

   ```
   fly sftp put private/about-me.toml /data/about-me.toml
   fly apps restart jobradar-sharad101
   ```

7. Open https://jobradar-sharad101.fly.dev. Any username works; the password is yours.

## Good to know

- After a code change, run `fly deploy --ha=false` again. The disk is kept.
- `fly logs` shows what the server is doing. The first download takes about a minute.
- `fly sftp put` does not replace files. To change your skills file, first run
  `fly ssh console -C "rm /data/about-me.toml"`, then repeat step 6.
- Resumes are not uploaded.
- To take it down for good, including your saved applications: `fly apps destroy jobradar-sharad101`.
