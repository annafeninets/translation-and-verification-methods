/** Runtime for Funny arrays. Unnamed package. */
public final class ImmutableIntArray {
    private final int[] data;

    private ImmutableIntArray(int[] data) {
        this.data = data;
    }

    public int length() {
        return data.length;
    }

    public int get(int idx) {
        if (idx < 0 || idx >= data.length)
            throw new ArrayIndexOutOfBoundsException(idx);
        return data[idx];
    }

    /** Functional update: returns new array of length max(old, idx+1), zeros in gaps. */
    public ImmutableIntArray with(int idx, int value) {
        if (idx < 0)
            throw new ArrayIndexOutOfBoundsException(idx);
        int newLen = Math.max(data.length, idx + 1);
        int[] nd = new int[newLen];
        System.arraycopy(data, 0, nd, 0, data.length);
        nd[idx] = value;
        return new ImmutableIntArray(nd);
    }

    public static ImmutableIntArray of(int... elems) {
        if (elems == null) elems = new int[0];
        int[] copy = new int[elems.length];
        System.arraycopy(elems, 0, copy, 0, elems.length);
        return new ImmutableIntArray(copy);
    }

    public static ImmutableIntArray copyOf(int[] src) {
        if (src == null) return of();
        return of(src);
    }

    @Override
    public String toString() {
        StringBuilder sb = new StringBuilder("[");
        for (int i = 0; i < data.length; i++) {
            if (i > 0) sb.append(", ");
            sb.append(data[i]);
        }
        return sb.append("]").toString();
    }
}
