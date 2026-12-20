function [x,z] = delete_nan(x,z)
% delete NaN
index = find(~isnan(z),1,'first'):find(~isnan(z),1,'last');
x = x(index);
z = z(index);
end