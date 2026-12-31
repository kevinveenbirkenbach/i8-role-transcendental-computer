# Small computers

A small computer brings its orders by SSH, or through a folder your cloud keeps in step. In this guide it is called `pi`. Choose any name of small letters.

## By SSH

The small computer needs a shell, rsync and SSH. The big computer needs an SSH server; if it is missing, `add` tells you how to install it.

1. On the small computer, make a key and show it:

   ```bash
   ssh-keygen -t ed25519 -N '' -f ~/.ssh/big
   cat ~/.ssh/big.pub
   ```

2. On the big computer, add the sender with the line you just saw:

   ```bash
   sudo transcendental-computer add pi "ssh-ed25519 AAAA..."
   ```

3. Copy [`order.sh`](../roles/svc-virt-transcendental-computer/files/sender/order.sh) to the small computer and send an order. `big.example` stands for the name or the address of your big computer, `my-film` is a [folder with an order](orders.md):

   ```bash
   RSYNC_RSH='ssh -i ~/.ssh/big' ./order.sh tc-pi@big.example my-film 60
   ```

The script waits up to 60 minutes and puts the result into `my-film-result`.

- If the connection breaks, or the small computer is switched off, the big one goes on. Give the same command again: it goes on where it stopped, and it never orders the same thing twice.
- To order the same thing once more on purpose, rename the folder.
- The script ends with 0 when the result is there, with 1 when the order failed, and with 3 when it is not ready yet.

The key opens only the folder of this sender. It opens no shell and no other folder.

## By Nextcloud or another cloud

You need a folder that the cloud program copies to the big computer, and that the small computer can write to.

```bash
sudo transcendental-computer add pi /home/me/Nextcloud/pi
```

Orders go into `orders`, answers come into `results`. The script works here too, with the folder on the small computer in place of the address:

```bash
./order.sh /home/pi/Nextcloud/pi my-film 60
```

The cloud may bring the file `DONE` before the film. So check `SHA256SUMS` before you use a result. The script does that for you.

## Let it run commands of its own

A sender can order films and videos. Commands of its own, for example the tests of a program, need your permission for exactly this sender. Read [what to know before](kinds.md#a-kind-that-asks-the-owner).

```bash
sudo transcendental-computer allow pi task
sudo transcendental-computer forbid pi task
```

## Remove a sender

```bash
sudo transcendental-computer remove pi
```

The key stops working at once. Orders and results stay, and only root can read them.
