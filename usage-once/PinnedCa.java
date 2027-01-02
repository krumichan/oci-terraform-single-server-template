import java.io.InputStreamReader;
import java.io.Reader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.attribute.PosixFilePermission;
import java.security.KeyStore;
import java.security.MessageDigest;
import java.security.cert.X509Certificate;
import java.util.Arrays;
import java.util.HexFormat;
import java.util.Set;

/** 読み取り専用の信頼ストアから、承認した公開 CA 一件だけを標準出力に返す。 */
public final class PinnedCa {
    private PinnedCa() {
    }

    /** 引数はストアと公開 DER の SHA-256 のみ。パスワードは非公開の標準入力から一度だけ受け取る。 */
    public static void main(String[] args) {
        char[] input = new char[1025];
        char[] password = null;
        int status = 1;
        try {
            if (args.length != 2 || !args[1].matches("[0-9a-fA-F]{64}")) {
                throw new IllegalArgumentException();
            }
            Path path = Path.of(args[0]);
            requireReadOnly(path);

            // 端末やコマンドラインにはパスワードを送らない。区切りは EOF のみ。
            int length = 0;
            try (Reader reader = new InputStreamReader(System.in, StandardCharsets.UTF_8.newDecoder())) {
                int value;
                while ((value = reader.read()) != -1) {
                    if (value == 0 || value == '\r' || value == '\n' || length >= 1024) {
                        throw new IllegalArgumentException();
                    }
                    input[length++] = (char) value;
                }
            }
            if (length == 0) {
                throw new IllegalArgumentException();
            }
            password = Arrays.copyOf(input, length);

            // JDK に形式の判定と完全性の検証を任せる。デフォルトの信頼ストアは使わない。
            KeyStore store = KeyStore.getInstance(path.toFile(), password);
            if (!Set.of("JKS", "PKCS12").contains(store.getType().toUpperCase(java.util.Locale.ROOT))) {
                throw new IllegalArgumentException();
            }
            byte[] der = approved(store, HexFormat.of().parseHex(args[1]));
            requireReadOnly(path);
            System.out.write(der);
            System.out.flush();
            if (!System.out.checkError()) {
                status = 0;
            }
        } catch (Exception failure) {
            // 例外の詳細、エントリ名、保存場所は出力しない。
            status = 1;
        } finally {
            Arrays.fill(input, '\0');
            if (password != null) {
                Arrays.fill(password, '\0');
            }
        }
        System.exit(status);
    }

    // 呼び出し元でも親ディレクトリとマウントを読み取り専用に固定する。
    private static void requireReadOnly(Path path) throws Exception {
        if (!path.isAbsolute() || !path.toRealPath().equals(path)
                || !Files.isRegularFile(path, LinkOption.NOFOLLOW_LINKS)
                || Files.size(path) < 1 || Files.size(path) > 16 * 1024 * 1024
                || !Files.getAttribute(path, "unix:nlink").equals(1)) {
            throw new IllegalArgumentException();
        }
        var permissions = Files.getPosixFilePermissions(path);
        if (permissions.contains(PosixFilePermission.OWNER_WRITE)
                || permissions.contains(PosixFilePermission.GROUP_WRITE)
                || permissions.contains(PosixFilePermission.OTHERS_WRITE)) {
            throw new IllegalArgumentException();
        }
    }

    // 鍵エントリの証明書チェーン、期限切れ、CA 以外の証明書は採用しない。
    private static byte[] approved(KeyStore store, byte[] digest) throws Exception {
        MessageDigest sha = MessageDigest.getInstance("SHA-256");
        var entries = store.aliases();
        while (entries.hasMoreElements()) {
            String alias = entries.nextElement();
            if (!store.isCertificateEntry(alias)
                    || !(store.getCertificate(alias) instanceof X509Certificate certificate)) {
                continue;
            }
            byte[] der = certificate.getEncoded();
            if (!MessageDigest.isEqual(sha.digest(der), digest)) {
                continue;
            }
            certificate.checkValidity();
            boolean[] usage = certificate.getKeyUsage();
            if (certificate.getBasicConstraints() < 0 || usage != null && (usage.length < 6 || !usage[5])) {
                throw new IllegalArgumentException();
            }
            return der;
        }
        throw new IllegalArgumentException();
    }
}
